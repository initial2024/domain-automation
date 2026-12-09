import datetime as dt
import unittest
import os
from unittest.mock import patch
from scripts.renewal_preflight import classify
from scripts.forwardemail_operations import register, api

class RenewalTests(unittest.TestCase):
    def test_buckets(self):
        today=dt.date(2026,12,9)
        rows=[{"is_permanent":False,"expires_at":str(today+dt.timedelta(days=n))} for n in (-1,0,1,2,3,4,7,8,15,16,30,31)]
        rows += [{"is_permanent":True},{"is_permanent":False}]
        c=classify("transfur",rows,today)
        self.assertEqual(c["review_0_30"],10)
        self.assertEqual(c["permanent"],1)
        self.assertEqual(c["unknown"],1)
        self.assertEqual(c["expired"],1)
    def test_wentian_renewal_date_not_expiry(self):
        self.assertEqual(classify("wentian",[{"renewal_date":"2027-01-01"}])["unknown"],1)
    def test_wentian_conflict(self):
        self.assertEqual(classify("wentian",[{"expires_at":"2027-01-01","expiresAt":"2027-02-01"}])["unknown"],1)
    def test_seus_date_mismatch(self):
        self.assertEqual(classify("seus",[{"expiresAt":"2026-12-16","daysToExpiry":30}],dt.date(2026,12,9))["unknown"],1)

class RegistrationTests(unittest.TestCase):
    def test_plan_never_writes(self):
        with patch("scripts.forwardemail_operations.fe_inventory",return_value=[]),patch("scripts.forwardemail_operations.api") as api_mock:
            register("token","noviq.wwxx.uk","plan","")
            api_mock.assert_not_called()
    def test_duplicate_never_writes(self):
        with patch("scripts.forwardemail_operations.fe_inventory",return_value=[{"name":"noviq.wwxx.uk"}]),patch("scripts.forwardemail_operations.api") as api_mock:
            register("token","noviq.wwxx.uk","apply","")
            api_mock.assert_not_called()
    def test_guard(self):
        with patch.dict(os.environ,{},clear=True),patch("scripts.forwardemail_operations.fe_inventory",return_value=[]),patch("scripts.forwardemail_operations.api") as api_mock:
            with self.assertRaises(ValueError): register("token","noviq.wwxx.uk","apply","REGISTER_FREE:noviq.wwxx.uk")
            api_mock.assert_not_called()
    def test_paid_or_catchall_rejected(self):
        for body in ({"domain":"noviq.wwxx.uk","plan":"team","catchall":False},{"domain":"noviq.wwxx.uk","plan":"free","catchall":True}):
            with self.assertRaises(ValueError):api("token","POST","/v1/domains",body)
    def test_apply_mock_and_postcheck(self):
        env={"GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_REPOSITORY":"initial2024/domain-automation","GITHUB_ACTOR":"initial2024","GITHUB_TRIGGERING_ACTOR":"initial2024","GITHUB_REF":"refs/heads/main","FORWARDEMAIL_REGISTRATION_ENABLED":"YES"}
        with patch.dict(os.environ,env,clear=True),patch("scripts.forwardemail_operations.require_unheld"),patch("scripts.forwardemail_operations.fe_inventory",side_effect=[[],[{"name":"noviq.wwxx.uk","plan":"free"}]]),patch("scripts.forwardemail_operations.api") as api_mock:
            register("token","noviq.wwxx.uk","apply","REGISTER_FREE:noviq.wwxx.uk")
            api_mock.assert_called_once_with("token","POST","/v1/domains",{"domain":"noviq.wwxx.uk","plan":"free","catchall":False})

if __name__=="__main__":unittest.main()
