import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import assistant_actions as aa
import pc_control as pc


SAMPLE_YOUTUBE_HTML_VIDEO_RENDERER = """
<!DOCTYPE html><html><body>
<script>
var ytInitialData = {
    "contents": {
        "twoColumnSearchResultsRenderer": {
            "primaryContents": {
                "sectionListRenderer": {
                    "contents": [{
                        "itemSectionRenderer": {
                            "contents": [{
                                "videoRenderer": {
                                    "videoId": "BddP6PYo2gs",
                                    "title": {"runs": [{"text": "Kesariya - Brahmāstra"}]}
                                }
                            }]
                        }
                    }]
                }
            }
        }
    }
};
</script>
</body></html>
"""

SAMPLE_YOUTUBE_HTML_COMPACT = """
{"compactVideoRenderer":{"videoId":"9bZkp7q19f0","title":{"simpleText":"PSY - GANGNAM STYLE"}}}
"""

SAMPLE_YOUTUBE_HTML_HREF_ONLY = """
<div><a href="/watch?v=dQw4w9WgXcQ">Rick Astley - Never Gonna Give You Up</a></div>
"""


class TestYouTubeResolver(unittest.TestCase):
    """Offline unit tests for YouTube video ID resolution and media playback."""

    def test_extract_video_id_video_renderer(self):
        vid = aa.extract_youtube_video_id(SAMPLE_YOUTUBE_HTML_VIDEO_RENDERER)
        self.assertEqual(vid, "BddP6PYo2gs")

    def test_extract_video_id_compact_renderer(self):
        vid = aa.extract_youtube_video_id(SAMPLE_YOUTUBE_HTML_COMPACT)
        self.assertEqual(vid, "9bZkp7q19f0")

    def test_extract_video_id_href_only(self):
        vid = aa.extract_youtube_video_id(SAMPLE_YOUTUBE_HTML_HREF_ONLY)
        self.assertEqual(vid, "dQw4w9WgXcQ")

    def test_extract_video_id_empty_and_garbage(self):
        self.assertIsNone(aa.extract_youtube_video_id(""))
        self.assertIsNone(aa.extract_youtube_video_id("<html><body>No video here</body></html>"))

    def test_resolve_youtube_video_with_mock_fetcher(self):
        def mock_fetcher(url):
            self.assertIn("search_query=Kesariya", url)
            return SAMPLE_YOUTUBE_HTML_VIDEO_RENDERER

        vid = aa.resolve_youtube_video("Kesariya", html_fetcher=mock_fetcher)
        self.assertEqual(vid, "BddP6PYo2gs")

    def test_resolve_youtube_video_fetch_error_returns_none(self):
        def failing_fetcher(url):
            raise TimeoutError("Connection timed out")

        vid = aa.resolve_youtube_video("Any Song", html_fetcher=failing_fetcher)
        self.assertIsNone(vid)

    def test_play_music_action_resolves_and_launches_direct_url(self):
        launched = []
        result = aa.play_music_action(
            "Kesariya",
            source="youtube",
            starter=launched.append,
            html_fetcher=lambda url: SAMPLE_YOUTUBE_HTML_VIDEO_RENDERER
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["video_id"], "BddP6PYo2gs")
        self.assertEqual(launched, ["https://www.youtube.com/watch?v=BddP6PYo2gs"])
        self.assertIn("Kesariya", result["message"])

    def test_play_music_action_falls_back_to_search_on_failure(self):
        launched = []
        result = aa.play_music_action(
            "Nonexistent Song XYZ",
            source="youtube",
            starter=launched.append,
            html_fetcher=lambda url: "<html>No matches</html>"
        )
        self.assertTrue(result["ok"])
        self.assertIsNone(result["video_id"])
        self.assertTrue(len(launched) == 1 and "results?search_query=" in launched[0])
        self.assertIn("search", result["message"].lower())

    def test_play_music_action_offline_mode_does_not_network_resolve(self):
        network_called = []
        def spy_fetcher(url):
            network_called.append(url)
            return SAMPLE_YOUTUBE_HTML_VIDEO_RENDERER

        launched = []
        result = aa.play_music_action(
            "Kesariya",
            source="youtube",
            starter=launched.append,
            intelligence_mode="offline",
            html_fetcher=spy_fetcher
        )
        self.assertTrue(result["ok"])
        self.assertEqual(network_called, [], "Network should not be queried in offline mode")
        self.assertIn("offline", result["message"].lower())

    def test_play_music_action_local_track_priority(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            music_dir = Path(tmpdir)
            song_file = music_dir / "Believer - Imagine Dragons.mp3"
            song_file.write_bytes(b"dummy mp3 data")

            launched = []
            result = aa.play_music_action(
                "Believer",
                source="local",
                starter=launched.append,
                music_dir=music_dir
            )
            self.assertTrue(result["ok"])
            self.assertEqual(launched, [str(song_file)])
            self.assertIn("Believer", result["message"])

    def test_pc_control_play_music_and_media_honesty(self):
        keys = []
        launched = []
        c = pc.PCControl(
            keypress=keys.append,
            starter=launched.append,
            intelligence_mode="hybrid"
        )
        # 1. Initially media play_pause has no last_played context
        res1 = c.media("play_pause")
        self.assertEqual(res1["message"], "Play/pause sent.")

        # 2. After playing Kesariya, last_played is recorded
        c.play_music("Kesariya", source="youtube")
        self.assertEqual(c.last_played, "Kesariya")

        # 3. Subsequent play_pause honestly cites Kesariya
        res2 = c.media("play_pause")
        self.assertIn("Kesariya", res2["message"])
        self.assertEqual(keys.count(pc.VK["play_pause"]), 2)


if __name__ == "__main__":
    unittest.main()
