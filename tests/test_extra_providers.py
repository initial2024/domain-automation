import datetime as dt
import unittest
from unittest.mock import patch
from scripts.extra_providers import fe_counts,tf_counts,fe_inventory,tf_inventory,report,read

class ProviderTests(unittest.TestCase):
    def test_fe_flags(self):
        rows=[{"name":"private.example","has_mx_record":True,"has_txt_record":True},
              {"has_mx_record":False,"has_txt_record":True},{}]
        self.assertEqual(fe_counts(rows),{"domains":3,"both_verified":1,"mx_unverified":1,"txt_unverified":0,"unknown":1})
        self.assertNotIn("private.example",report("forwardemail",fe_counts(rows)))

    def test_fe_pages(self):
        pages=[([{"id":"1"}],{"X-Page-Count":"2","X-Page-Current":"1"}),
               ([{"id":"2"}],{"X-Page-Count":"2","X-Page-Current":"2","X-Item-Count":"2"})]
        with patch("scripts.extra_providers.read",side_effect=pages):
            self.assertEqual(len(fe_inventory("token")),2)

    def test_fe_duplicate(self):
        pages=[([{"id":"1"}],{"X-Page-Count":"2"}),
               ([{"id":"1"}],{"X-Page-Count":"2"})]
        with patch("scripts.extra_providers.read",side_effect=pages):
            with self.assertRaises(ValueError): fe_inventory("token")

    def test_tf_expiry_and_permanent(self):
        rows=[{"is_permanent":True},{"is_permanent":False,"expires_at":"2027-12-09"},
              {"is_permanent":False,"expires_at":"2027-01-01"},
              {"is_permanent":False,"expires_at":"2026-12-16"},
              {"is_permanent":False,"expires_at":"2026-12-08"},{}]
        c=tf_counts(rows,dt.date(2026,12,9))
        self.assertEqual([c[k] for k in ("permanent","healthy","warning","critical","expired","unknown")],[1]*6)
        self.assertEqual(c["nearest_days"],-1)

    def test_tf_pagination_refuses(self):
        with patch("scripts.extra_providers.read",return_value=({"domains":[{}],"total":2},{})):
            with self.assertRaises(ValueError): tf_inventory("token")

    def test_reject_unapproved_endpoint(self):
        with self.assertRaises(ValueError): read("transfur","/v1/renew","token")
        with self.assertRaises(ValueError): read("forwardemail","/v1/account","token")

if __name__=="__main__":
    unittest.main()
