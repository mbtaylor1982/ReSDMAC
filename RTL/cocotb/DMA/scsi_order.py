"""Pin-level select/strobe ordering, including project guard margins.

WD33C93A requires nonnegative select setup/hold. The historical default reserves
5 ns before and 20 ns after each strobe. Margin tests request 25 ns setup;
fitted and board budgets remain separate. Start after reset has completed.
"""
import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

from board import value


def start(board, min_setup_ns=5):
    board.scsi_order = []

    async def monitor():
        signals = {"DACK": board.d.dack_n, "CS": board.d.css_n,
                   "RE": board.d.ior_n, "WE": board.d.iow_n}
        previous = {k: value(s) for k, s in signals.items()}
        asserted = {}
        active = {}
        pending = {}
        while True:
            await Timer(100, units="ps")
            now = float(get_sim_time(units="ns"))
            current = {k: value(s) for k, s in signals.items()}
            for select in ("DACK", "CS"):
                if previous[select] and not current[select]:
                    asserted[select] = now
            for strobe in ("RE", "WE"):
                if previous[strobe] and not current[strobe]:
                    selected = [k for k in ("DACK", "CS") if not current[k]]
                    assert len(selected) == 1, "Strobe needs exactly one of CS/DACK"
                    select = selected[0]
                    setup = now - asserted[select]
                    assert setup >= min_setup_ns - 0.1, f"{select} setup before {strobe}: {setup:.1f} ns"
                    row = dict(select=select, strobe=strobe, setup_ns=setup)
                    board.scsi_order.append(row)
                    active[strobe] = row
                if not previous[strobe] and current[strobe]:
                    row = active.pop(strobe)
                    row["end_ns"] = now
                    pending[row["select"]] = row
            for select in ("DACK", "CS"):
                if not previous[select] and current[select]:
                    assert not any(r["select"] == select for r in active.values()), \
                        f"{select} released during active strobe"
                    assert select in pending, f"{select} released without completed strobe"
                    row = pending.pop(select)
                    hold = now - row["end_ns"]
                    assert hold >= 19.9, f"{select} hold after {row['strobe']}: {hold:.1f} ns"
                    row["hold_ns"] = hold
            previous = current

    board.tasks.append(cocotb.start_soon(monitor()))


def complete(board, count):
    assert len(board.scsi_order) == count, "Unexpected number of peripheral strobes"
    assert all("hold_ns" in row for row in board.scsi_order), "Select did not release"
