import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from radar import read,run,timestamp,summarize

NOW = timestamp("2026-12-27")
def check(*titles):
    return run([dict(title=t) for t in titles],NOW)["counts"]["stories"]

class Tests(unittest.TestCase):
    def test_sample(self):
        report = run(read(Path(__file__).with_name("sample.json")),NOW)
        self.assertEqual(report["counts"],dict(input=9,stories=3,duplicates=2,filtered=4))
        self.assertEqual([s["score"] for s in report["stories"]],[95,88,55])
        self.assertEqual({d["reason"] for d in report["stories"][0]["duplicates"]},{"same URL","similar headline"})
    def test_amounts(self):
        self.assertEqual(check("A SaaS vendor raises $10M","A SaaS vendor raises $20M"),2)
    def test_noise(self):
        self.assertEqual(check("Cloud cover","SaaSified","Sponsored CRM","TV subscription","CRM launches"),1)
    def test_dates(self):
        rows = [dict(title="SaaS quarterly update",date=d) for d in ("2026-12-01","2026-12-27","invalid")]
        for order in (rows,rows[::-1]):
            self.assertEqual(len(run(order,NOW)["stories"]),2)
    def test_missing_body(self):
        self.assertIsNone(run([{"title":"CRM report"}])["stories"][0]["summary"])
    def test_summary(self):
        body = "CRM sales increased. CRM sales increased. The CRM team expanded. Rain fell."
        self.assertEqual(summarize(body,"CRM sales"),"CRM sales increased. The CRM team expanded.")
    def test_csv(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)/"test.csv"
            p.write_text("headline,description\nMarket update,SaaS sales rose.\n")
            self.assertEqual(run(read(p))["stories"][0]["summary"],"SaaS sales rose.")
    def test_invalid(self):
        self.assertEqual(run([None,{},dict(title="CRM",url="bad")])["counts"]["filtered"],3)
    def test_query_ids(self):
        rows = [dict(title=f"CRM {i}",url=f"https://example.org/?id={i}") for i in (1,2)]
        self.assertEqual(len(run(rows)["stories"]),2)
    def test_duplicate_supplies_body(self):
        rows = [dict(title="CRM update",date="2026-12-27"),dict(title="CRM update",body="Sales rose.")]
        self.assertEqual(run(rows,NOW)["stories"][0]["summary"],"Sales rose.")
