import json
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch
from relevance import acceptance_decision, operational_relevance, count_rejection, record_monitoring
from refresh import canonical, publisher_feed, record
from source_reviews import incident_review, review_state, record_decision
import regulatory
import refresh
from tempfile import TemporaryDirectory
from email.utils import format_datetime
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
PROFILE = json.loads((ROOT / "operational-profile.json").read_text())
REGISTRY = json.loads((ROOT / "sources.json").read_text())
TODAY = date(2026,12,21)
SOURCE = "Federal Register · OSHA"
URL = "https://www.federalregister.gov/documents/2026/12/21/test"
ARTICLE = dict(title="New trench protection rule", url=URL, date=TODAY.isoformat(), source="OSHA",
               category="OSHA regulations and enforcement",kind="Final rule", regions=["US"])
SCORE = dict(score=90, explanation="Trench protection")


class AcceptanceTests(unittest.TestCase):
    def decide(self, article=None, score=SCORE, existing=(), link=lambda url:url, source=SOURCE):
        return acceptance_decision(article or ARTICLE,PROFILE,REGISTRY,source,today=TODAY,
                                   score=score,check_link=link,canonical=canonical,existing=existing)

    def test_accept(self):
        audit,url,reason = self.decide()
        self.assertIsNone(reason)
        self.assertEqual(url,URL)
        self.assertEqual(audit["decision"],"auto")
        self.assertEqual(audit["score"],90)
        self.assertEqual(audit["explanation"],SCORE["explanation"])

    def test_below_threshold(self):
        with patch("relevance.publisher_identity", wraps=__import__("relevance").publisher_identity):
            self.assertEqual(self.decide(score={"score":39,"explanation":"unrelated"})[2],"belowRelevance")

    def test_untrusted_host_and_protocol(self):
        for url in ("https://www.federalregister.gov.evil.invalid/article","http://www.federalregister.gov/article"):
            self.assertEqual(self.decide(dict(ARTICLE,url=url))[2],"untrustedPublisher")
        self.assertEqual(self.decide(link=lambda url:"https://example.invalid/stolen")[2],"untrustedPublisher")

    def test_duplicate_url_title_and_document(self):
        self.assertEqual(self.decide(existing=[dict(ARTICLE,url=URL+"?utm_source=test")])[2],"duplicate")
        self.assertEqual(self.decide(existing=[dict(ARTICLE,url=URL+"/else",title="NEW trench protection rule!")])[2],"duplicate")
        self.assertEqual(self.decide(dict(ARTICLE,document="test"),existing=[dict(ARTICLE,url=URL+"/else",title="Other",document="test")])[2],"duplicate")

    def test_window_edges(self):
        for age in (0,90):
            self.assertIsNone(self.decide(dict(ARTICLE,date=(TODAY-timedelta(days=age)).isoformat()))[2])
        for age in (-1,91):
            self.assertEqual(self.decide(dict(ARTICLE,date=(TODAY-timedelta(days=age)).isoformat()))[2],"outsideWindow")

    def test_link_failure(self):
        def failed(url): raise OSError("HTTP 403")
        self.assertEqual(self.decide(link=failed)[2],"unverifiedLink")

    def test_source_alias(self):
        a=dict(ARTICLE,url="https://news.agc.org/article")
        self.assertIsNone(self.decide(a,source="AGC Construction Risk Insights")[2])
        self.assertEqual(self.decide(a,source="OSHA · National releases")[2],"untrustedPublisher")

    def test_exact_publisher_link_repairs_keep_archive_identity(self):
        for old, new in refresh.PUBLISHER_URL_REPAIRS.items():
            article = dict(ARTICLE, url=old, relatedSources=[["Source", old]], alternateUrls=[old])
            refresh.repair_archived_links(article)
            self.assertEqual(article["url"], new)
            self.assertEqual(article["previousPublisherUrl"], old)
            self.assertEqual(article["relatedSources"], [["Source", new]])
            self.assertEqual(refresh.canonical(old), refresh.canonical(new))
            self.assertEqual(refresh.publisher_url(old + "/unrelated"), old + "/unrelated")
            self.assertEqual(article["date"], ARTICLE["date"])
            refresh.repair_archived_links(article)
            self.assertEqual(article["previousPublisherUrl"], old)

    def test_200_verification_pages_are_not_articles(self):
        for heading in ("Just a moment...", "Vercel Security Checkpoint", "Access Denied", "404 | Department of Transportation", "Verify you are human"):
            self.assertTrue(refresh.inaccessible_html(("<html><title>" + heading + "</title></html>").encode()))
        self.assertFalse(refresh.inaccessible_html(b"<title>Construction safety guidance</title><script src='/captcha.js'></script>"))
        self.assertFalse(refresh.inaccessible_html(b"<title>Security checks improve safety</title>"))

    def test_reason_counts(self):
        counts={}
        count_rejection(counts,"duplicate")
        count_rejection(counts,"belowRelevance")
        self.assertEqual(counts["rejections"],{"duplicate":1,"belowRelevance":1})
        self.assertEqual(counts["duplicates"],1)
        self.assertEqual(counts["excluded"],1)

    def test_performance_history_is_bounded_and_idempotent(self):
        data={}
        first={"name":"Construction Dive","ok":True,"added":3,"checkedAt":"2026-12-12T12:00:00Z"}
        latest={"name":"Construction Dive","ok":False,"added":0,"checkedAt":"2026-12-21T12:00:00Z"}
        record_monitoring(data,[first],first["checkedAt"],"regular")
        record_monitoring(data,[latest],latest["checkedAt"],"regular")
        record_monitoring(data,[latest],latest["checkedAt"],"regular")
        days=data["monitoring"]["sourcePerformance"]["regular:Construction Dive"]["days"]
        self.assertEqual(list(days),["2026-12-21"])
        self.assertEqual(days["2026-12-21"]["attempts"],1)
        self.assertEqual(days["2026-12-21"]["failed"],1)

    def test_human_review(self):
        matter=dict(ARTICLE,kind="Incident report")
        reviews={}
        self.assertTrue(incident_review(matter,"",[],reviews,"2026-12-21T12:00:00Z"))
        pending=review_state(reviews,[],{})[0]["pending"][0]
        approved=record_decision(reviews,[],pending["id"],"approve","","reviewer")
        self.assertFalse(incident_review(matter,"",approved,reviews,"2026-12-21T12:00:00Z"))
        declined=record_decision(reviews,[],pending["id"],"decline","Needs verification","reviewer")
        self.assertTrue(incident_review(matter,"",declined,reviews,"2026-12-21T12:00:00Z"))

    def test_feed_discovery_only_same_publisher(self):
        page="https://www.laborpress.org/category/blue-collar-buzz/"
        html=b'<link rel="alternate" type="application/rss+xml" href="https://evil.invalid/rss"><link rel="alternate" type="application/rss+xml" href="/category/blue-collar-buzz/feed/">'
        with patch("refresh.download",return_value=html),patch("refresh.rss",return_value=iter([])) as rss:
            list(publisher_feed(page,"LaborPress"))
            rss.assert_called_once_with(page+"feed/","LaborPress",stats=None)
        with patch("refresh.download",return_value=b'<link rel="alternate" type="application/rss+xml" href="https://evil.invalid/rss">'):
            with self.assertRaises(ValueError):list(publisher_feed(page,"LaborPress"))

    def test_regulatory_uses_shared_rules_and_tracks_duplicate(self):
        registry=dict(REGISTRY,priorityRegulatory=[dict(name=SOURCE,publisher="OSHA",host="www.federalregister.gov",method="Federal Register API",url="https://www.federalregister.gov/api/v1/documents.json")])
        row={"publication_date":TODAY.isoformat(),"title":"Construction trench rule"}
        article=dict(ARTICLE)
        data={"articles":[]}
        def enrich(a):a["relevance"]=SCORE
        with patch("regulatory.collect",return_value=[row]),patch("regulatory.verify",side_effect=lambda *a:dict(article)):
            regulatory.run(data,registry,None,record,"2026-12-21T15:00:00+00:00",enrich,profile=PROFILE,check_link=lambda u:u,canonical=canonical,history=[])
            regulatory.run(data,registry,None,record,"2026-12-21T16:00:00+00:00",enrich,profile=PROFILE,check_link=lambda u:u,canonical=canonical,history=[])
        self.assertEqual(len(data["articles"]),1)
        self.assertEqual(data["articles"][0]["acceptance"]["decision"],"auto")
        self.assertEqual(data["priorityChecks"][SOURCE]["rejections"]["duplicate"],1)

    def test_priority_regulation_uses_exact_verified_official_alternate(self):
        source=next(s for s in REGISTRY["priorityRegulatory"] if s["name"]==SOURCE)
        registry=dict(REGISTRY,priorityRegulatory=[source])
        title="Construction trench protection standard"
        number="2026-12345"
        row=dict(title=title,html_url=URL,document_number=number,
                 publication_date=TODAY.isoformat(),type="Rule")
        official=f"https://www.govinfo.gov/content/pkg/FR-{TODAY}/html/{number}.htm"
        detail=source["url"].removesuffix(".json")+"/"+number+".json"
        def download(endpoint):
            if endpoint == detail: return json.dumps(row).encode()
            if endpoint == official:
                return f"<h1>{title}</h1> Federal Register December 21, 2026 [FR Doc No: {number}]".encode()
            raise AssertionError(endpoint)
        def enrich(article): article["relevance"]=SCORE
        def link(url):
            if url==URL: raise OSError("HTTP 403")
            self.assertEqual(url,official)
            return url
        data={"articles":[]}
        with patch("regulatory.collect",return_value=[row]):
            regulatory.run(data,registry,download,record,"2026-12-21T15:00:00+00:00",enrich,
                           profile=PROFILE,check_link=link,canonical=canonical,history=[])
            regulatory.run(data,registry,download,record,"2026-12-21T16:00:00+00:00",enrich,
                           profile=PROFILE,check_link=link,canonical=canonical,history=[])
        self.assertEqual(len(data["articles"]),1)
        article=data["articles"][0]
        self.assertEqual(article["url"],official)
        self.assertEqual(article["federalRegisterUrl"],URL)
        self.assertEqual(article["acceptance"]["publisher"],"GovInfo · Federal Register")
        check=data["priorityChecks"][SOURCE]
        self.assertTrue(check["ok"])
        self.assertEqual(check["officialAlternates"],1)
        self.assertEqual(check["duplicates"],1)
        self.assertEqual(check["updated"],0)
        self.assertNotIn("retryFrom",check)
        self.assertNotIn(SOURCE,REGISTRY.get("articlePublisherAliases",{}))

        def run_with(f, link):
            data={"articles":[]}
            with patch("regulatory.collect",return_value=[row]):
                regulatory.run(data,registry,f,record,"2026-12-21T15:00:00+00:00",enrich,
                               profile=PROFILE,check_link=link,canonical=canonical,history=[])
            self.assertFalse(data["articles"])
            check=data["priorityChecks"][SOURCE]
            self.assertFalse(check["ok"])
            self.assertEqual(check["unverifiedLinks"],1)
            self.assertTrue(check["retryFrom"])
        def wrong_document(endpoint):
            return download(endpoint).replace(number.encode(),b"2026-99999") if endpoint==official else download(endpoint)
        run_with(wrong_document,link)
        def unavailable(_): raise OSError("HTTP 403")
        run_with(download,unavailable)

    def test_partial_link_coverage_counts_as_incomplete(self):
        data={}
        check=dict(name="Example",ok=True,unverifiedLinks=2,added=1,checkedAt="2026-12-21T15:00:00Z")
        record_monitoring(data,[check],check["checkedAt"],"regular")
        stats=data["monitoring"]["sourcePerformance"]["regular:Example"]["days"]["2026-12-21"]
        self.assertEqual(stats["failed"],1)
        self.assertEqual(stats["added"],1)

    def test_industry_refresh_publishes_relevant_fixture_and_preserves_daily_checks(self):
        published = format_datetime(datetime.now(timezone.utc))
        url = "https://www.constructiondive.com/news/test-hub-fall-protection-fixture/"
        body = f"""<rss version="2.0"><channel><item><title>Construction contractors review new fall protection guidance on utility jobsites</title>
        <link>{url}</link><pubDate>{published}</pubDate>
        <description>Fall protection and jobsite safety during highway construction.</description></item>
        <item><title>Celebrity concert at a stadium</title><link>https://www.constructiondive.com/news/irrelevant-test/</link>
        <pubDate>{published}</pubDate><description>Music event.</description></item></channel></rss>""".encode()
        def fetch(endpoint,*args,**kwargs):
            if endpoint == refresh.DIVE:return body
            raise OSError("fixture unavailable")
        with TemporaryDirectory() as directory:
            snapshot = Path(directory)/"data.js"
            snapshot.write_text((ROOT/"site/data.js").read_text())
            before=json.loads(snapshot.read_text().removeprefix(refresh.PREFIX).removesuffix(";\n"))
            (Path(directory)/"traffic.html").write_text((ROOT/"site/traffic.html").read_text())
            with patch.object(refresh,"DATA",snapshot), patch.object(refresh,"download",side_effect=fetch), \
                    patch.object(refresh,"original_article",side_effect=lambda url:url), patch.object(regulatory,"run"):
                refresh.refresh(industry_only=True)
                after=json.loads(snapshot.read_text().removeprefix(refresh.PREFIX).removesuffix(";\n"))
            item=next(a for a in after["articles"] if a["url"]==url)
            self.assertEqual(item["acceptance"]["decision"],"auto")
            check=next(c for c in after["sources"] if c["name"]=="Construction Dive")
            self.assertEqual(check["added"],1)
            self.assertEqual(check["discovered"],2)
            self.assertEqual(check["outOfScope"],1)
            self.assertEqual(after["statistics"],before["statistics"])
            curated = json.loads(refresh.CURATED_ARTICLES.read_text())
            archived_titles = {refresh.normalized_title(article["title"]) for article in after["articles"]}
            self.assertTrue(all(refresh.normalized_title(article["title"]) in archived_titles for article in curated))
            self.assertTrue(after["monitoring"]["lastIndustryAttempt"])

    def test_operations_signal(self):
        battery=dict(ARTICLE,title="Battery energy storage installation safety",source="Construction Dive",category="Electrical safety")
        self.assertIn("Electrical & Energy Infrastructure",operational_relevance(battery,PROFILE)["areas"])
        unrelated=dict(ARTICLE,title="Holiday concert scheduled",source="Construction Dive",regions=["VI"],category="Industry research and best practices")
        self.assertLess(operational_relevance(unrelated,PROFILE)["score"],40)


if __name__ == "__main__": unittest.main()
