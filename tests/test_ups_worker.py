import unittest

from ups_worker import UpsWorker


class FakeHidDevice:
    def __init__(self, chunks):
        self.chunks = list(chunks)
        self.writes = []

    def write(self, payload):
        self.writes.append(payload)
        return 9

    def read(self, _size, timeout_ms=0):
        return list(self.chunks.pop(0)) if self.chunks else []


class WorkerReadTests(unittest.TestCase):
    def test_reads_and_joins_hid_chunks_without_nonblocking_mode(self):
        worker = UpsWorker()
        device = FakeHidDevice(
            [
                b"(238.2 238.2 236.7 029 50.0 29.9 --.- 00001000",
                b"\r",
            ]
        )
        worker._device = device

        telemetry, raw = worker._read_q1()

        self.assertEqual(device.writes, [b"\x00Q1\r\x00\x00\x00\x00"])
        self.assertIn(b"\r", raw)
        self.assertIsNotNone(telemetry)
        self.assertEqual(telemetry.load_pct, 29)


if __name__ == "__main__":
    unittest.main()
