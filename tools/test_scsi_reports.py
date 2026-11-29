"""Check edge-specific uncertainty and diagnostic report interpretation."""
from pathlib import Path
import tempfile
import unittest

from scsi_uncertainty import uncertainty
from summarize_scsi_data import properties
from check_scsi_order import analyze as analyze_order
from check_scsi_interface import register_tx_change


class TimingReportContracts(unittest.TestCase):
    def test_cpu_write_contract_does_not_promote_unqualified_masters(self):
        # At 25 MHz, recognition precedes AS release by a whole clock;
        # the write-data hold specification is #25 (7 ns), not read spec #29.
        earliest_data_change = 170 + 40 + 7
        self.assertLess(185, earliest_data_change)
        self.assertEqual(register_tx_change("mc68030-25mhz"), 225)
        self.assertGreater(register_tx_change("mc68030-25mhz"), earliest_data_change)
        self.assertEqual(register_tx_change("unqualified"), 185)
        for contract in ("unqualified", "mc68030-25mhz"):
            self.assertEqual(register_tx_change(contract, retain_register_write=True), 225)
        with self.assertRaises(KeyError):
            register_tx_change("any-accelerator", retain_register_write=True)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "report.txt"

    def test_uncertainty_keeps_direction_edge_and_check_type(self):
        self.path.write_text(
            "; set_clock_uncertainty ; -setup ; -fall_from ; [get_clocks {SCLK}] ; -rise_to ; [get_clocks {PLL}] ; 0.150 ; Generated ;\n"
            "; set_clock_uncertainty ; -hold ; -fall_from ; [get_clocks {SCLK}] ; -rise_to ; [get_clocks {PLL}] ; 0.170 ; Generated ;\n"
            "; set_clock_uncertainty ; -setup ; -rise_from ; [get_clocks {PLL}] ; -fall_to ; [get_clocks {SCLK}] ; 0.170 ; Generated ;\n"
            "; set_clock_uncertainty ; ; -fall_from ; [get_clocks {SCLK}] ; -fall_to ; [get_clocks {SCLK}] ; 0.070 ; Generated ;\n")
        self.assertEqual(uncertainty(self.path, "SCLK (INVERTED)", "PLL", "setup"), .150)
        self.assertEqual(uncertainty(self.path, "SCLK (INVERTED)", "PLL", "hold"), .170)
        self.assertEqual(uncertainty(self.path, "PLL", "SCLK (INVERTED)", "setup"), .170)
        for check in ("setup", "hold"):
            self.assertEqual(uncertainty(self.path, "SCLK (INVERTED)", "SCLK (INVERTED)", check), .070)
        with self.assertRaises(ValueError):
            uncertainty(self.path, "SCLK", "PLL", "setup")

    def test_duplicate_uncertainty_is_not_silently_selected(self):
        row = "; set_clock_uncertainty ; ; -rise_from ; [get_clocks {SCLK}] ; -rise_to ; [get_clocks {SCLK}] ; 0.070 ; Generated ;\n"
        self.path.write_text(row + row)
        with self.assertRaises(ValueError):
            uncertainty(self.path, "SCLK", "SCLK", "setup")

    def test_input_capture_uses_path_summary_edge_and_full_required_time(self):
        # Reduced Quartus report: the compact summary omits the inverted edge.
        self.path.write_text(
            "; Summary of Paths ;\n; PD_PORT[3] ; rx[3] ; n/a ; SCLK ;\n"
            "Path #1: Setup slack is 95.373\n"
            "; From Node ; PD_PORT[3] ;\n; To Node ; rx[3] ;\n"
            "; Launch Clock ; n/a ;\n; Latch Clock ; SCLK (INVERTED) ;\n"
            "; Data Arrival Time ; 7.448 ;\n; Data Required Time ; 102.821 ;\n")
        row, = properties(self.path)
        self.assertEqual(row["capture_clock"], "SCLK (INVERTED)")
        # Remove the diagnostic 100 ns allowance, retaining destination insertion.
        self.assertAlmostEqual(row["required"] - 100 - row["arrival"], -4.627)
        # Hand budget: 200 - 4.627 - 10.917 - 180 - 10 - 3 - .070.
        self.assertAlmostEqual(200 + row["required"] - 100 - row["arrival"]
                               - 10.917 - 180 - 10 - 3 - .070, -8.614)

    def test_missing_report_path_fails_closed(self):
        self.path.write_text("Report Timing: Found 0 setup paths\n")
        with self.assertRaises(ValueError):
            properties(self.path)

    def test_select_setup_profile_preserves_historical_event_separation(self):
        root = Path(self.temp.name)
        for pin in ("IOR", "IOW", "DACK", "CSS"):
            for edge in ("fall", "rise"):
                for kind in ("setup", "hold"):
                    if pin in ("IOR", "IOW"):
                        source = "RE_pin" if pin == "IOR" else "WE_pin"
                    else:
                        source = ("DACK" if pin == "DACK" else "SCSI_CS")
                        source += "_hold" if edge == "rise" else "_o"
                    (root / f"Slow__{pin}_{edge}_{kind}.txt").write_text(
                        f"Found 1 {kind} paths\n; From Node ; scsi|{source} ;\n"
                        "; Data Arrival Time ; 8.0 ;\n")
        old = analyze_order(root, "staged", assertion_reserve=25, release_reserve=20)
        new = analyze_order(root, "select-setup", assertion_reserve=25, release_reserve=20)
        self.assertTrue(all(r["assertion_margin_ns"] == 10 and not r["reserve_met"] for r in old))
        self.assertTrue(all(r["assertion_margin_ns"] == 50 and r["reserve_met"] for r in new))
        self.assertEqual([r["release_margin_ns"] for r in old],
                         [r["release_margin_ns"] for r in new])


if __name__ == "__main__":
    unittest.main()
