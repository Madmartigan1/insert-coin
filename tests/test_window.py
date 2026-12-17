"""--windowed: the window is at most three quarters of the desktop either way (drawn at 1920 x 1080 and scaled)."""
import support  # noqa: F401  (must come first: points HOME etc. at a temp dir)
import os, unittest
from unittest import mock
from insertcoin import window


class WindowSize(unittest.TestCase):
    def test_a_big_desktop_keeps_the_window_as_it_was(self):
        self.assertIsNone(window.size_for((1920, 1080), (2560, 1440)))            # exactly three quarters
        self.assertIsNone(window.size_for((1920, 1080), (3840, 2160)))

    def test_a_desktop_the_size_of_the_picture_gets_a_smaller_window(self):
        self.assertEqual(window.size_for((1920, 1080), (1920, 1080)), (1440, 810))

    def test_the_shape_follows_the_picture_on_other_desktops(self):
        self.assertEqual(window.size_for((1920, 1080), (1368, 912)), (1026, 577))  # a small laptop at 200 %
        self.assertEqual(window.size_for((1920, 1080), (1280, 1024)), (960, 540))

    def test_never_tiny_and_never_without_a_desktop(self):
        self.assertEqual(window.size_for((1920, 1080), (640, 480)), (640, 360))
        self.assertIsNone(window.size_for((1920, 1080), (0, 0)))



class DrawnOnWindows(unittest.TestCase):
    """Windows draws with Direct3D 9 by default, which shows only black in a window made smaller: such a window is
    drawn with Direct3D 11 instead. Full screen, a window that fits, and Linux are left as they were."""
    def pick(self, platform, desktop, already=None):
        env = {} if already is None else {"SDL_RENDER_DRIVER": already}
        with mock.patch.dict(os.environ, env, clear=False), mock.patch.object(window.sys, "platform", platform), \
             mock.patch("pygame.display.get_desktop_sizes", return_value=[desktop]):
            if already is None: os.environ.pop("SDL_RENDER_DRIVER", None)
            window.prepare((1920, 1080)); return os.environ.get("SDL_RENDER_DRIVER")

    def test_a_window_made_smaller(self):
        self.assertEqual(self.pick("win32", (1920, 1080)), "direct3d11")

    def test_left_alone_otherwise(self):
        self.assertIsNone(self.pick("win32", (2560, 1440)))                        # it fits: not made smaller
        self.assertIsNone(self.pick("linux", (1920, 1080)))
        self.assertEqual(self.pick("win32", (1920, 1080), already="opengl"), "opengl")   # the player's own choice


if __name__ == "__main__": unittest.main()
