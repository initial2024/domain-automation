import datetime as dt
import os
import unittest
from unittest.mock import patch

from scripts.seus_operations import valid_domain, mx_plan, expiry_days, ensure_guard, ensure_mx


class SafeSEUSOperationsTests(unittest.TestCase):
    def test_domain_validation(self):
        self.assertEqual(valid_domain("Example.WWXX.UK."), "example.wwxx.uk")
        for invalid in ("", "-test.wwxx.uk", "a..uk", "a/b.uk", "a_b.uk", "example"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                valid_domain(invalid)

    def test_existing_mx_is_idempotent(self):
        records=[
            {"name":"@", "type":"MX","content":"mx1.forwardemail.net","priority":0},
            {"name":"@", "type":"MX","content":"mx2.forwardemail.net.","priority":0},
            {"name":"abc","type":"TXT","content":"secret"},
        ]
        plan=mx_plan(records,"test.wwxx.uk")
        self.assertEqual(plan,{"existing":2,"missing":[],"conflicts":0})

    def test_conflict_refuses_replacement(self):
        plan=mx_plan([{"name":"@", "type":"MX","content":"another.provider","priority":10}],
                     "test.wwxx.uk")
        self.assertEqual(plan["conflicts"],1)
        self.assertEqual(len(plan["missing"]),2)

    def test_renewal_date(self):
        self.assertEqual(expiry_days("2027-01-08",dt.date(2026,12,9)),30)
        with self.assertRaises(ValueError):
            expiry_days("invalid")

    def test_guard_requires_owner_enable_and_confirmation(self):
        env={"GITHUB_REPOSITORY":"initial2024/domain-automation",
             "GITHUB_ACTOR":"initial2024","GITHUB_TRIGGERING_ACTOR":"initial2024","GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_REF":"refs/heads/main","SEUS_PRODUCTION_WRITES_ENABLED":"YES"}
        with patch.dict(os.environ,env,clear=True):
            ensure_guard("mx","test.wwxx.uk","APPLY:mx:test.wwxx.uk")
            with self.assertRaises(ValueError):
                ensure_guard("mx","test.wwxx.uk","WRONG")
            with self.assertRaises(ValueError):
                ensure_guard("renew","test.wwxx.uk","APPLY:renew:test.wwxx.uk")
        with patch.dict(os.environ,{**env,"SEUS_PRODUCTION_WRITES_ENABLED":"NO"},clear=True):
            with self.assertRaises(ValueError):
                ensure_guard("mx","test.wwxx.uk","APPLY:mx:test.wwxx.uk")

    def test_plan_never_writes(self):
        with patch("scripts.seus_operations.read_zone",return_value=("fakeid",[])):
            with patch("scripts.seus_operations.request") as mock_request:
                ensure_mx("secret","test.wwxx.uk",False,"")
                mock_request.assert_not_called()

    def test_conflicts_abort_apply(self):
        records=[{"name":"@", "type":"MX","content":"thirdparty.example","priority":10}]
        with patch("scripts.seus_operations.read_zone",return_value=("fakeid",records)):
            with patch("scripts.seus_operations.request") as mock_request:
                with self.assertRaises(ValueError):
                    ensure_mx("secret","test.wwxx.uk",True,"")
                mock_request.assert_not_called()


    def test_embedded_priority_is_accepted(self):
        rows=[
            {"name":"@","type":"MX","content":"0 mx1.forwardemail.net","priority":0},
            {"name":"@","type":"MX","content":"0 mx2.forwardemail.net","priority":0},
        ]
        self.assertEqual(mx_plan(rows,"test.wwxx.uk"),
                         {"existing":2,"missing":[],"conflicts":0})
        rows[0]["priority"]=10
        self.assertEqual(mx_plan(rows,"test.wwxx.uk")["conflicts"],1)


if __name__=="__main__":
    unittest.main()
