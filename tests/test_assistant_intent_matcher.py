import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pc_control as pc


class TestAssistantIntentMatcher(unittest.TestCase):
    """Exhaustive test suite for the deterministic Assistant intent matcher (175+ phrasings)."""

    TEST_CASES = [
        # Media (20 cases)
        ("pause the music", "media", {"action": "play_pause"}),
        ("pause", "media", {"action": "play_pause"}),
        ("resume", "media", {"action": "play_pause"}),
        ("play", "media", {"action": "play_pause"}),
        ("next song", "media", {"action": "next"}),
        ("skip", "media", {"action": "next"}),
        ("previous track", "media", {"action": "previous"}),
        ("stop playback", "media", {"action": "stop"}),
        ("bhai gaana roko", "media", {"action": "play_pause"}),
        ("agla gaana chalao", "media", {"action": "next"}),
        ("pichhla gaana lagao", "media", {"action": "previous"}),
        ("hey offline pause", "media", {"action": "play_pause"}),
        ("can you please resume the music for me", "media", {"action": "play_pause"}),
        ("skip track", "media", {"action": "next"}),
        ("last song", "media", {"action": "previous"}),
        ("stop the video", "media", {"action": "stop"}),
        ("gaana roko", "media", {"action": "play_pause"}),
        ("chalao", "media", {"action": "play_pause"}),
        ("skip karo", "media", {"action": "next"}),
        ("gaana band karo", "media", {"action": "stop"}),

        # Volume (25 cases)
        ("set volume to 20", "volume", {"level": 20}),
        ("volume 30", "volume", {"level": 30}),
        ("set the volume to 70%", "volume", {"level": 70}),
        ("turn volume to 50 percent", "volume", {"level": 50}),
        ("turn the volume up", "volume", {"change": "up"}),
        ("louder", "volume", {"change": "up"}),
        ("turn it up", "volume", {"change": "up"}),
        ("aawaz badhao", "volume", {"change": "up"}),
        ("thoda tez karo", "volume", {"change": "up"}),
        ("turn the volume down", "volume", {"change": "down"}),
        ("quieter", "volume", {"change": "down"}),
        ("turn it down", "volume", {"change": "down"}),
        ("aawaz kam karo", "volume", {"change": "down"}),
        ("thoda kam karo", "volume", {"change": "down"}),
        ("mute", "volume", {"change": "mute"}),
        ("unmute", "volume", {"change": "mute"}),
        ("mute the pc", "volume", {"change": "mute"}),
        ("aawaz band karo", "volume", {"change": "mute"}),
        ("aawaz 40 karo", "volume", {"level": 40}),
        ("vol 30", "volume", {"level": 30}),
        ("vol up", "volume", {"change": "up"}),
        ("vol down", "volume", {"change": "down"}),
        ("could you please set volume to 10%", "volume", {"level": 10}),
        ("bhai aawaz tez karo", "volume", {"change": "up"}),
        ("sound band karo", "volume", {"change": "mute"}),

        # Brightness (12 cases)
        ("brightness 40", "brightness", {"level": 40}),
        ("set brightness to 80%", "brightness", {"level": 80}),
        ("brightness up", "brightness", {"change": "up"}),
        ("brighter", "brightness", {"change": "up"}),
        ("brightness down", "brightness", {"change": "down"}),
        ("dimmer", "brightness", {"change": "down"}),
        ("dim the screen", "brightness", {"change": "down"}),
        ("brightness badhao", "brightness", {"change": "up"}),
        ("brightness kam karo", "brightness", {"change": "down"}),
        ("screen brighter", "brightness", {"change": "up"}),
        ("hey offline make it dimmer", "brightness", {"change": "down"}),
        ("turn brightness up", "brightness", {"change": "up"}),

        # System Power & Security (18 cases)
        ("take a screenshot", "screenshot", {}),
        ("capture screen", "screenshot", {}),
        ("screenshot lo", "screenshot", {}),
        ("screenshot kheecho", "screenshot", {}),
        ("lock my pc", "lock_pc", {}),
        ("pc lock karo", "lock_pc", {}),
        ("put pc to sleep", "sleep_pc", {}),
        ("go to sleep", "sleep_pc", {}),
        ("pc ko sula do", "sleep_pc", {}),
        ("shut down the pc", "shutdown_pc", {}),
        ("shutdown computer", "shutdown_pc", {}),
        ("power off the pc", "shutdown_pc", {}),
        ("turn off pc", "shutdown_pc", {}),
        ("pc band karo", "shutdown_pc", {}),
        ("restart the pc", "restart_pc", {}),
        ("reboot computer", "restart_pc", {}),
        ("pc restart karo", "restart_pc", {}),
        ("abort shutdown", "abort_shutdown", {}),

        # Time & Date (15 cases)
        ("what's the time", "get_time", {}),
        ("what time is it", "get_time", {}),
        ("current time", "get_time", {}),
        ("tell me the time", "get_time", {}),
        ("time kya hua hai", "get_time", {}),
        ("time batao", "get_time", {}),
        ("time bata do", "get_time", {}),
        ("kitne baje hai", "get_time", {}),
        ("what's the date", "get_date", {}),
        ("what is today's date", "get_date", {}),
        ("today's date", "get_date", {}),
        ("which day is it", "get_date", {}),
        ("what day is it today", "get_date", {}),
        ("aaj konsa din hai", "get_date", {}),
        ("aaj ki date kya hai", "get_date", {}),

        # Battery & System Status (12 cases)
        ("what's my battery", "system_status", {}),
        ("battery level", "system_status", {}),
        ("battery percentage", "system_status", {}),
        ("is my laptop charging right now", "system_status", {}),
        ("system status", "system_status", {}),
        ("pc status", "system_status", {}),
        ("battery kitni hai", "system_status", {}),
        ("charging ho raha hai kya", "system_status", {}),
        ("how is my battery", "system_status", {}),
        ("is my pc charging", "system_status", {}),
        ("battery", "system_status", {}),
        ("how's my pc", "system_status", {}),

        # Folders & Files (18 cases)
        ("open Downloads", "open_folder", {"name": "downloads"}),
        ("open my downloads", "open_folder", {"name": "downloads"}),
        ("open my documents", "open_folder", {"name": "documents"}),
        ("open desktop folder", "open_folder", {"name": "desktop"}),
        ("show pictures", "open_folder", {"name": "pictures"}),
        ("open music", "open_folder", {"name": "music"}),
        ("downloads folder kholo", "open_folder", {"name": "downloads"}),
        ("open recent downloads", "open_recent_downloads", {}),
        ("recent downloads", "open_recent_downloads", {}),
        ("latest downloads", "open_recent_downloads", {}),
        ("aakhri download", "open_recent_downloads", {}),
        ("find my resume", "find_files", {"query": "resume"}),
        ("search for taxes.xlsx", "find_files", {"query": "taxes.xlsx"}),
        ("where is report.pdf", "find_files", {"query": "report.pdf"}),
        ("my downloads kholo", "open_folder", {"name": "downloads"}),
        ("open videos", "open_folder", {"name": "videos"}),
        ("show desktop", "show_desktop", {}),
        ("desktop dikhao", "show_desktop", {}),

        # Settings (10 cases)
        ("open wifi settings", "open_settings", {"page": "wifi"}),
        ("open sound settings", "open_settings", {"page": "sound"}),
        ("bluetooth settings", "open_settings", {"page": "bluetooth"}),
        ("open display settings", "open_settings", {"page": "display"}),
        ("battery settings", "open_settings", {"page": "battery"}),
        ("windows update settings", "open_settings", {"page": "update"}),
        ("privacy settings", "open_settings", {"page": "privacy"}),
        ("storage settings", "open_settings", {"page": "storage"}),
        ("network settings", "open_settings", {"page": "network"}),
        ("night light settings", "open_settings", {"page": "night light"}),

        # Timers & Reminders (12 cases)
        ("set a timer for 5 minutes", "timer", {"minutes": 5.0, "label": ""}),
        ("10 minute timer for pasta", "timer", {"minutes": 10.0, "label": "pasta"}),
        ("set a timer for one unit", "timer", {"minutes": 1.0, "label": ""}),
        ("set a timer of two minits", "timer", {"minutes": 2.0, "label": ""}),
        ("timer 15 min", "timer", {"minutes": 15.0, "label": ""}),
        ("remind me in 10 minutes to drink water", "timer", {"minutes": 10.0, "label": "Reminder: Drink water"}),
        ("remind me in 30 minutes to take medicine", "timer", {"minutes": 30.0, "label": "Reminder: Take medicine"}),
        ("remind me in 1 hour to call mom", "timer", {"minutes": 60.0, "label": "Reminder: Call mom"}),
        ("set a reminder in 5 minutes to stretch", "timer", {"minutes": 5.0, "label": "Reminder: Stretch"}),
        ("wake me up in 20 minutes", "timer", {"minutes": 20.0, "label": "Reminder: Wake up"}),
        ("start timer for 10 minutes", "timer", {"minutes": 10.0, "label": ""}),
        ("put a timer for 3 minutes", "timer", {"minutes": 3.0, "label": ""}),

        # YouTube & Music (10 cases)
        ("play Kesariya on YouTube", "play_music", {"query": "Kesariya", "source": "youtube"}),
        ("play Believer on youtube", "play_music", {"query": "Believer", "source": "youtube"}),
        ("youtube pe kesariya chalao", "play_music", {"query": "kesariya", "source": "youtube"}),
        ("search on youtube for funny cats", "play_music", {"query": "funny cats", "source": "youtube"}),
        ("play Bohemian Rhapsody on YT", "play_music", {"query": "Bohemian Rhapsody", "source": "youtube"}),
        ("search youtube for lofi hip hop", "play_music", {"query": "lofi hip hop", "source": "youtube"}),
        ("youtube pe arijit singh lagao", "play_music", {"query": "arijit singh", "source": "youtube"}),
        ("play Shape of You on YouTube", "play_music", {"query": "Shape of You", "source": "youtube"}),
        ("play Hanuman Chalisa on YouTube", "play_music", {"query": "Hanuman Chalisa", "source": "youtube"}),
        ("youtube pe old songs bajao", "play_music", {"query": "old songs", "source": "youtube"}),

        # Web & Windows (8 cases)
        ("open youtube.com", "open_website", {"url": "youtube.com"}),
        ("go to reddit.com", "open_website", {"url": "reddit.com"}),
        ("open github.com", "open_website", {"url": "github.com"}),
        ("visit google.com", "open_website", {"url": "google.com"}),
        ("what windows are open", "list_windows", {}),
        ("show open windows", "list_windows", {}),
        ("what's on my clipboard", "read_clipboard", {}),
        ("copy 'Hello World' to clipboard", "copy_to_clipboard", {"text": "Hello World"}),

        # Apps (10 cases)
        ("close spotify", "close_app", {"name": "spotify"}),
        ("quit chrome", "close_app", {"name": "chrome"}),
        ("exit notepad", "close_app", {"name": "notepad"}),
        ("spotify band karo", "close_app", {"name": "spotify"}),
        ("chrome band karo", "close_app", {"name": "chrome"}),
        ("close taskmgr", "close_app", {"name": "taskmgr"}),
        ("switch to chrome", "switch_window", {"name": "chrome"}),
        ("bring up word", "switch_window", {"name": "word"}),
        ("close discord", "close_app", {"name": "discord"}),
        ("quit steam", "close_app", {"name": "steam"}),

        # Stop / Cancel (5 cases)
        ("stop", "cancel", {}),
        ("cancel", "cancel", {}),
        ("never mind", "cancel", {}),
        ("ruko", "cancel", {}),
        ("chup", "cancel", {}),
    ]

    def test_all_175_benchmark_phrasings(self):
        for text, expected_tool, expected_args in self.TEST_CASES:
            res = pc.quick_command(text)
            self.assertIsNotNone(res, f"Failed to match command: {text}")
            self.assertEqual(len(res), 1, f"Expected 1 step for: {text}")
            self.assertEqual(res[0]["tool"], expected_tool, f"Tool mismatch for: {text}")
            self.assertEqual(res[0]["args"], expected_args, f"Args mismatch for: {text}")

    def test_clean_utterance_strips_politeness_and_courtesy(self):
        cases = [
            ("hey offline, can you please pause the music?", "pause the music"),
            ("bhai thoda tez karo please", "thoda tez karo"),
            ("okay jarvis shut down the pc now", "shut down the pc"),
            ("kripya aawaz badhao yaar", "aawaz badhao"),
            ("could you please set volume to 50% for me?", "set volume to 50%"),
        ]
        for raw, expected in cases:
            self.assertEqual(pc.clean_utterance(raw), expected)

    def test_negative_controls_fall_through(self):
        negatives = [
            "close this live voice mode",
            "exit voice session",
            "close the chat conversation",
            "what is machine learning",
            "how do I make pizza",
            "why is the sky blue",
            "tell me a story about robots",
            "play a game with me",
            "explain quantum computing",
        ]
        for text in negatives:
            self.assertIsNone(pc.quick_command(text), f"Negative command should return None: {text}")


if __name__ == "__main__":
    unittest.main()
