import sqlite3
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory

from visit_counter import VisitServer, VisitStore, bot_reason

# Real strings; the same ones guard dohyeon-kr/metrics api/test/bots.test.js.
PEOPLE = [
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/27.0 Mobile/15E148 Safari/604.1 KAKAOTALK/26.10.3 (INAPP)",
    "Mozilla/5.0 (Linux; Android 14; SM-S918N Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/131.0.6778.135 Mobile Safari/537.36;KAKAOTALK 2410960",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 27_2_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/24B156 Instagram 458.0.0.33.128 (iPhone18,3; iOS 27_2_1; ko_KR; ko; scale=3.00; 1206x2622; IABMV/1; 1131889781) Safari/604.1",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 27_2_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/24B156 Barcelona 458.0.0.33.128 (iPhone15,4; iOS 27_2_1; ko_KR; ko; scale=3.00; 1179x2556; IABMV/1; 1131985825)",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 NAVER(inapp; search; 2000; 12.15.4; 15PRO)",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 [FBAN/FBIOS;FBAV/521.0.0.41.106;FBBV/739381512;FBDV/iPhone16,2;FBMD/iPhone;FBSN/iOS;FBSV/18.5;FBSS/3;FBCR/;FBID/phone;FBLC/ko_KR;FBOP/80]",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 DaumApps/8.27.1 DaumDevice/mobile",
    "Mozilla/5.0 (Linux; Android 13; CUBOT KINGKONG 9 Build/TP1A.220624.014) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36",
    "",
]
BOTS = {
    "meta": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36 (compatible; meta-webindexer/1.1 (+https://developers.facebook.com/docs/sharing/webmasters/crawler))",
    "google": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; Googlebot/2.1; +http://www.google.com/bot.html) Chrome/141.0.7390.122 Safari/537.36",
    "bing": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm) Chrome/116.0.1938.76 Safari/537.36",
    "naver": "Mozilla/5.0 (compatible; Yeti/1.1; +https://naver.me/spd)",
    "daum": "Mozilla/5.0 (compatible; Daum/4.1; +http://cs.daum.net/faq/15/4118.html?faqId=28966)",
    "ai": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; GPTBot/1.2; +https://openai.com/gptbot)",
    "preview": "kakaotalk-scrap/1.0",
    "headless": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) HeadlessChrome/159.0.0.0 Safari/537.36",
    "other": "Mozilla/5.0 (compatible; ExaSearchBot/1.0; +https://crawler.exa.ai/)",
}


class BotReasonTest(unittest.TestCase):
    def test_people_are_not_bots(self) -> None:
        for agent in PEOPLE:
            self.assertIsNone(bot_reason(agent), agent)
        self.assertIsNone(bot_reason(None))

    def test_bots_get_their_reason(self) -> None:
        for reason, agent in BOTS.items():
            self.assertEqual(bot_reason(agent), reason, agent)


class BotVisitTest(unittest.TestCase):
    def test_bots_are_answered_but_only_counted(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "visits.sqlite"
            server = VisitServer(("127.0.0.1", 0), VisitStore(path))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                def post(target: str, agent: str) -> int:
                    client = HTTPConnection(*server.server_address)
                    client.request("POST", target, body=b"{}", headers={"Content-Type": "application/json", "User-Agent": agent})
                    response = client.getresponse()
                    response.read()
                    client.close()
                    return response.status

                for target in ("/api/visit", "/api/visit/post/about-seamless-works"):
                    self.assertEqual(post(target, BOTS["meta"]), 200)
                    self.assertEqual(post(target, PEOPLE[0]), 200)
            finally:
                server.shutdown()
                server.server_close()
            with sqlite3.connect(path) as db:
                self.assertEqual(db.execute("SELECT SUM(total) FROM stats_daily").fetchone()[0], 1)
                self.assertEqual(db.execute("SELECT total FROM stats_post_views").fetchone()[0], 1)
                self.assertEqual(db.execute("SELECT reason, total FROM bot_visits").fetchall(), [("meta", 2)])


if __name__ == "__main__":
    unittest.main()
