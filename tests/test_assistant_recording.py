import unittest
from types import SimpleNamespace

from assistant_actions import AppIndex
from live_voice import session_command
from pc_control import PCControl, quick_command
from voice_runtime import sanitize_spoken_text


class AssistantRecordingTests(unittest.TestCase):
    def test_commands_from_recording(self):
        self.assertEqual(quick_command("Close all of the Chrome windows open in background"),
                         [{"tool": "close_app", "args": {"name": "Chrome"}}])
        self.assertEqual(quick_command("Close File Explorer")[0]["args"]["name"], "File Explorer")
        self.assertEqual(quick_command("Stop stop open Microsoft Store"),
                         [{"tool": "open_app", "args": {"name": "Microsoft Store"}}])
        self.assertEqual(quick_command("Can you turn off my Bluetooth on laptop?"),
                         [{"tool": "set_radio", "args": {"radio": "bluetooth", "state": "off"}}])
        self.assertEqual(session_command("Okay, end this assistant call."), "exit")
        self.assertIsNone(session_command("Explain how to end this assistant call"))
        self.assertEqual(session_command("Stop. Stop. Stop!"), "interrupt")
        self.assertIsNone(session_command("Stop stop open Microsoft Store"))

    def test_natural_rephrases_from_second_recording(self):
        self.assertEqual(quick_command("Now close the Settings which is open in background."),
                         [{"tool": "close_app", "args": {"name": "Settings"}}])
        self.assertEqual(quick_command("Open Kalyani song on YouTube."),
                         [{"tool": "play_music", "args": {"query": "Kalyani song", "source": "youtube"}}])
        self.assertEqual(quick_command("Could you pause the song? Pause the open song.")[0]["tool"], "media")

    def test_launch_rejects_brand_substitute(self):
        apps = [
            {"name": "Lenovo AvatarMaster", "source": "start menu", "target": "avatar"},
            {"name": "Microsoft Edge", "source": "start menu", "target": "edge"},
            {"name": "Microsoft Store", "source": "windows", "target": "ms-windows-store:"},
        ]
        launched = []
        control = PCControl(app_index=AppIndex([lambda: apps]), starter=launched.append)
        with self.assertRaisesRegex(ValueError, "couldn't find"):
            control.open_app("Lenovo Vantage")
        control.open_app("Microsoft Store")
        self.assertEqual(launched, ["ms-windows-store:"])

    def test_named_media_uses_verified_pause_without_send_key(self):
        result = SimpleNamespace(returncode=0, stdout="Paused")
        def runner(args):
            self.assertIn("TryPauseAsync()", args[-1])
            self.assertNotIn("TryTogglePlayPauseAsync()", args[-1])
            return result
        control = PCControl(runner=runner, keypress=lambda _: self.fail("Unexpected global media key"))
        self.assertEqual(control.pause_named_media("Kalyani")["message"], "Paused Kalyani.")
        result.stdout = "Mismatch"
        with self.assertRaisesRegex(RuntimeError, "current media session"):
            control.pause_named_media("Kalyani")

    def test_radio_requires_verified_state_and_validates_input(self):
        commands, opened = [], []
        result = SimpleNamespace(returncode=0, stdout="Verified:Off")
        control = PCControl(runner=lambda args: (commands.append(args), result)[1], starter=opened.append)
        self.assertEqual(control.set_radio("bluetooth", "off")["message"], "Bluetooth is off.")
        self.assertIn("::Off", commands[0][-1])
        self.assertEqual(control.tools["set_radio"].risk, "confirm")
        with self.assertRaises(ValueError):
            control.set_radio("bluetooth", "Off; invalid")
        self.assertEqual(len(commands), 1)
        result.stdout = "DeniedByUser"
        with self.assertRaisesRegex(RuntimeError, "denied access"):
            control.set_radio("bluetooth", "off")
        self.assertEqual(opened, ["ms-settings:bluetooth"])
        result.stdout = "Unverified"
        with self.assertRaisesRegex(RuntimeError, "did not confirm"):
            control.set_radio("bluetooth", "off")
        self.assertEqual(len(opened), 1)

    def test_speech_omits_code_and_table_and_decodes_html(self):
        text = "Caf&#233; &amp; **Logitech G HUB**.\n| Parameters | Speed |\n| --- | --- |\n| Hidden | Hidden |\n\n"
        text += chr(96) * 3 + "py\nprint('secret')\n" + chr(96) * 3
        spoken = sanitize_spoken_text(text)
        self.assertIn("Café", spoken)
        self.assertIn("Logitech G Hub", spoken)
        self.assertIn("table is available", spoken)
        self.assertNotIn("Hidden", spoken)
        self.assertNotIn("secret", spoken)
        self.assertNotIn("&amp;", spoken)

    def test_everyday_phrasings_are_instant(self):
        cases = {
            "play kesariya": ("play_music", {"query": "kesariya", "source": "youtube"}),
            "kesariya gaana chalao": ("play_music", {"query": "kesariya", "source": "youtube"}),
            "put on lofi music": ("play_music", {"query": "lofi music", "source": "youtube"}),
            "chrome kholo": ("open_app", {"name": "chrome"}),
            "start notepad": ("open_app", {"name": "notepad"}),
            "make it a bit louder": ("volume", {"change": "up"}),
            "max volume": ("volume", {"level": 100}),
            "continue playing": ("media", {"action": "play_pause"}),
            "play the next song": ("media", {"action": "next"}),
            "go back to the last song": ("media", {"action": "previous"}),
            "open the latest download": ("open_recent_downloads", {}),
            "show me my pictures": ("open_folder", {"name": "pictures"}),
            "how much battery do i have": ("system_status", {}),
            "search google for best laptops": ("open_website", {"url": "https://www.google.com/search?q=best+laptops"}),
        }
        for phrase, (tool, args) in cases.items():
            with self.subTest(phrase=phrase):
                self.assertEqual(quick_command(phrase), [{"tool": tool, "args": args}])
        for phrase in ("play it", "play music", "play a game with me", "start a timer for 5 minutes", "start over"):
            with self.subTest(phrase=phrase):
                steps = quick_command(phrase) or [{"tool": None}]
                self.assertNotIn(steps[0]["tool"], {"play_music", "open_app"})

    def test_open_named_site_when_no_app_is_installed(self):
        opened = []
        control = PCControl(app_index=AppIndex([lambda: [{"name": "Notepad", "source": "windows", "target": "notepad.exe"}]]),
                            starter=opened.append)
        self.assertEqual(control.open_app("YouTube")["url"], "https://www.youtube.com")
        with self.assertRaisesRegex(ValueError, "couldn't find"):
            control.open_app("Totally Unknown App")
        self.assertEqual(opened, ["https://www.youtube.com"])

    def test_play_installed_game_launches_it(self):
        games = [{"name": "Minecraft", "source": "epic", "target": "minecraft-target"}]
        opened = []
        control = PCControl(app_index=AppIndex([lambda: games]), starter=opened.append)
        self.assertEqual(control.play_music("minecraft")["message"], "Launching Minecraft.")
        self.assertEqual(opened, ["minecraft-target"])

    def test_ambiguous_app_becomes_clarifying_choices(self):
        from assistant_agent import AssistantAgent
        steps = [{"tool": "open_app", "status": "error", "message": "Which app did you mean: Steam or Steam VR? Say its full name."}]
        self.assertEqual(AssistantAgent._clarifying_choices(steps), ["Open Steam", "Open Steam VR"])
        self.assertEqual(AssistantAgent._clarifying_choices([{"tool": "open_app", "status": "error", "message": "I couldn't find an installed app named X."}]), [])
