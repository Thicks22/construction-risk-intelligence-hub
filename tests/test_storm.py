import unittest
from unittest.mock import patch
from urllib.error import HTTPError
import weather_storm as storm

NOW = storm.instant("2026-01-01T12:00:00Z")


class StormWatch(unittest.TestCase):
    def setUp(self):
        self.loc = storm.location(dict(zone="America/St_Thomas",lat=2,lon=2),NOW)

    def test_polygon(self):
        outer = [[0,0],[4,0],[4,4],[0,4],[0,0]]
        hole = [[1,1],[3,1],[3,3],[1,3],[1,1]]
        self.assertTrue(storm.contains(self.loc,dict(type="MultiPolygon",coordinates=[[outer]])))
        self.assertFalse(storm.contains(self.loc,dict(type="Polygon",coordinates=[outer,hole])))

    def test_caps_and_units(self):
        props = dict(updateTime=NOW.isoformat(),windGust=dict(uom="wmoUnit:km_h-1",values=[
            dict(validTime=f"2026-01-0{i}T12:00:00Z/PT1H",value=v*1.609344)
            for i,v in enumerate([30,40,55,55],1)]))
        with patch.object(storm,"fetch",return_value=dict(properties=props)):
            storm.grid(self.loc,"",NOW)
        self.assertEqual([d["level"] for d in self.loc["days"][:4]],["Watch","Elevated","High","Watch"])
        self.assertEqual(len(self.loc["days"][3]["reasons"]),3)
        self.assertAlmostEqual(storm.convert(6.35,"wmoUnit:mm","in"),0.25)
        self.assertAlmostEqual(storm.convert(152.4,"wmoUnit:mm","in"),6)

    def test_tropical(self):
        p = dict(status="Actual",messageType="Alert",effective=NOW.isoformat(),
                 expires="2026-01-02T04:00:00Z",event="Hurricane Watch")
        with patch.object(storm,"fetch",return_value=dict(features=[
                dict(properties=p),dict(properties=dict(p,expires=NOW.isoformat()))])):
            storm.alerts(self.loc,"https://api.weather.gov/alerts/active",NOW)
        first,second=self.loc["days"][:2]
        self.assertEqual(first["level"],"High")
        self.assertEqual(len(first["alerts"]),1)
        self.assertFalse(second["alerts"])

    def test_issued_warning_keeps_expected_event_interval(self):
        now = storm.instant("2026-12-28T04:05:27Z")
        loc = storm.location(dict(zone="America/New_York",lat=40.79,lon=-73.41),now)
        alert = dict(status="Actual",messageType="Alert",effective="2026-12-27T20:00:00-05:00",
                     onset="2026-12-28T04:00:00-05:00",expires="2026-12-28T04:00:00-05:00",
                     ends="2026-12-28T19:00:00-05:00",event="High Wind Warning")
        stale = dict(alert,expires=now.isoformat(),event="Winter Storm Warning")
        cancelled = dict(alert,messageType="Cancel")
        with patch.object(storm,"fetch",return_value=dict(features=[
                dict(properties=a) for a in (alert,stale,cancelled)])):
            storm.alerts(loc,"https://api.weather.gov/alerts/active",now)
        self.assertFalse(loc["days"][0]["alerts"])
        monday = loc["days"][1]
        self.assertEqual(monday["level"],"High")
        self.assertEqual([a["event"] for a in monday["alerts"]],["High Wind Warning"])
        self.assertEqual(monday["alerts"][0]["expires"], alert["expires"])
        self.assertEqual(monday["alerts"][0]["end"], alert["ends"])
        self.assertFalse(loc["days"][2]["alerts"])

    def test_alert_links_use_individual_nws_notice(self):
        urn = "urn:oid:2.49.0.1.840.0.fixture.001.1"
        exact = storm.API + "/alerts/" + urn
        props = dict(status="Actual",messageType="Alert",effective=NOW.isoformat(),
                     expires="2026-01-02T04:00:00Z",event="High Wind Warning",id=urn)
        for feature in (dict(id=exact,properties=props),
                        dict(properties=dict(props,**{"@id":exact})),
                        dict(properties=props)):
            self.assertEqual(storm.alert_publication_url(feature),exact)
        with patch.object(storm,"fetch",return_value=dict(features=[dict(id=exact,properties=props)])):
            storm.alerts(self.loc,"https://api.weather.gov/alerts/active?point=2,2",NOW)
        self.assertEqual(self.loc["days"][0]["alerts"][0]["url"],exact)
        self.assertEqual(self.loc["days"][0]["reasons"][0]["url"],exact)
        self.assertEqual(storm.alert_publication_url({"properties":{"id":"https://evil.invalid/alerts/urn:oid:fixture"}}),
                         "https://www.weather.gov/alerts")

    def test_partial(self):
        def read(url):
            if url.startswith(storm.API):
                raise HTTPError(url,403,"private",{},None)
            return {"features":[]}
        with patch.object(storm,"fetch",read),patch("builtins.print"):
            snapshot=storm.generate(NOW)
        self.assertTrue(snapshot["checks"]["SPC Day 1"]["ok"])
        self.assertEqual(snapshot["checks"]["OKX · HWO"]["error"],"HTTP 403")
        self.assertIsNone(snapshot["locations"]["nyc"]["days"][0]["level"])

    def test_independent_fields(self):
        rows = [{"validTime":"2026-01-01T12:00:00Z/PT2H","value":90}]
        props = dict(updateTime=NOW.isoformat(), windGust=dict(uom="wmoUnit:km_h-1",values=rows),
                     probabilityOfThunder=dict(values=rows),snowfallAmount=dict(values=rows))
        with patch.object(storm,"fetch",return_value=dict(properties=props)):
            storm.grid(self.loc,"",NOW)
        self.assertEqual(self.loc["days"][0]["level"],"High")
        self.assertIn("snowfallAmount",self.loc["missing"])
