"""The built-in player's sound buffer: what the game makes, and what the sound card actually takes (both go in the
log, so a silent game shows whether the sound got lost in Insert Coin or after it)."""
import threading, unittest
import support  # noqa: F401  (sets up a throwaway HOME before anything else is imported)
import engine


def buffer(rate=48000):
    a = engine.AudioOut.__new__(engine.AudioOut)              # no sound device: the parts that count
    a.buf, a.lock, a.rate, a.produced, a.played, a.closing = bytearray(), threading.Lock(), rate, 0, 0, False
    a.target = int(rate * 0.05) * 4; a.limit = a.target * 4
    return a


class Sound(unittest.TestCase):
    def test_what_the_card_takes_is_counted(self):
        a = buffer(); a.push(bytes(range(200)) * 4)            # 800 bytes = 200 stereo frames
        out = bytearray(512); a._feed(None, out)
        self.assertEqual((a.produced, a.played, a.queued()), (800, 512, 288))
        self.assertEqual(bytes(out), (bytes(range(200)) * 4)[:512])
        out = bytearray(512); a._feed(None, out)                # only 288 left: the rest is silence
        self.assertEqual((a.played, bytes(out[288:])), (800, bytes(224)))

    def test_nothing_counts_while_closing(self):
        a = buffer(); a.push(bytes(400)); a.closing = True
        a._feed(None, bytearray(256)); self.assertEqual(a.played, 0)

    def test_the_sound_system_is_named(self):
        self.assertIsInstance(engine.sound_system(), str)


if __name__ == "__main__":
    unittest.main()
