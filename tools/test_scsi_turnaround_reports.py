import tempfile
import unittest
from pathlib import Path

from summarize_scsi_turnaround import SECTIONS, datasheet, gaps


class TurnaroundReports(unittest.TestCase):
    def fixture(self, clock="Rise", missing=False):
        lines = []
        for section in SECTIONS:
            lines += [f"; {section} ;", "; PD_PORT[*] ; SCLK ; 999 ; 999 ; Rise ; pll|clk[1] ;"]
            for bit in range(7 if missing else 8):
                lines.append(f"; PD_PORT[{bit}] ; SCLK ; 25.5 ; 26.0 ; {clock} ; pll|clk[1] ;")
        return "\n".join(lines)

    def test_explicit_high_z_tables_and_primary_clock_reference(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp)/"datasheet.txt"
            p.write_text(self.fixture())
            result = datasheet(p)
            self.assertEqual(set(result), set(SECTIONS))
            # Ignore aggregate rows. The primary-clock delay includes the
            # 10 ns phase already present in the sampled RTL event times.
            self.assertEqual(result["Output Disable Times"][0]["values_ns"], [15.5, 16.0])

    def test_missing_endpoint_or_changed_clock_fails_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp)/"datasheet.txt"
            for content in (self.fixture(missing=True), self.fixture(clock="Fall")):
                p.write_text(content)
                with self.assertRaises(ValueError):
                    datasheet(p)

    def test_ownership_gaps_and_overlap_do_not_depend_on_data_values(self):
        events = []
        for n in range(4):
            t = n*100
            events.extend([dict(time_ns=t, fpga=0, wd=1),
                           dict(time_ns=t+20, fpga=0, wd=0),
                           dict(time_ns=t+50, fpga=1, wd=0),
                           dict(time_ns=t+70, fpga=0, wd=0)])
        trace = dict(events=events, overlaps=[])
        self.assertEqual(gaps(trace), dict(read_to_write=[30]*4, write_to_read=[30]*3))
        events[2]["wd"] = 1
        with self.assertRaisesRegex(ValueError, "overlap"):
            gaps(trace)
