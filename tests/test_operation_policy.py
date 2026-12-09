import os
import unittest
from unittest.mock import patch
from scripts.operation_policy import require_unheld,require_owner_dispatch
from scripts.seus_operations import mx_plan,ensure_mx,renew
from scripts.forwardemail_operations import register

OWNER={"GITHUB_REPOSITORY":"initial2024/domain-automation","GITHUB_ACTOR":"initial2024","GITHUB_TRIGGERING_ACTOR":"initial2024","GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_REF":"refs/heads/main","SEUS_PRODUCTION_WRITES_ENABLED":"YES","SEUS_RENEW_WRITES_ENABLED":"YES","FORWARDEMAIL_REGISTRATION_ENABLED":"YES"}

class PolicyTests(unittest.TestCase):
    def test_hold(self):
        for domain in ("UPICE.WWXX.UK.","x.noviq.wwxx.uk","typical.kk5.uk"):
            with self.assertRaises(ValueError):require_unheld(domain)
        require_unheld("other.example")
    def test_owner_dispatch(self):
        with patch.dict(os.environ,OWNER,clear=True):require_owner_dispatch()
        for key,value in (("GITHUB_REF","refs/heads/other"),("GITHUB_EVENT_NAME","push"),("GITHUB_TRIGGERING_ACTOR","different"),("GITHUB_ACTOR","different")):
            with patch.dict(os.environ,{**OWNER,key:value},clear=True):
                with self.assertRaises(ValueError):require_owner_dispatch()
    def test_held_mx_and_register_never_write(self):
        with patch.dict(os.environ,OWNER,clear=True),patch("scripts.seus_operations.read_zone",return_value=("id",[])),patch("scripts.seus_operations.request") as req:
            with self.assertRaises(ValueError):ensure_mx("token","noviq.wwxx.uk",True,"APPLY:mx:noviq.wwxx.uk")
            req.assert_not_called()
        with patch.dict(os.environ,OWNER,clear=True),patch("scripts.forwardemail_operations.fe_inventory",return_value=[]),patch("scripts.forwardemail_operations.api") as req:
            with self.assertRaises(ValueError):register("token","upice.wwxx.uk","apply","REGISTER_FREE:upice.wwxx.uk")
            req.assert_not_called()
    def test_disabled_duplicate_mx(self):
        a={"name":"@","type":"MX","content":"0 mx1.forwardemail.net","priority":0}
        b={"name":"@","type":"MX","content":"0 mx2.forwardemail.net","priority":0}
        self.assertEqual(mx_plan([a,a,b],"example.org")["conflicts"],1)
        self.assertEqual(mx_plan([{**a,"disabled":True},b],"example.org")["missing"],["mx1.forwardemail.net"])
    def test_mx_concurrent_change_blocks_write(self):
        conflict={"name":"@","type":"MX","content":"5 other.example","priority":5}
        with patch.dict(os.environ,OWNER,clear=True),patch("scripts.seus_operations.read_zone",side_effect=[("id",[]),("id",[conflict])]),patch("scripts.seus_operations.request") as req:
            with self.assertRaises(ValueError):ensure_mx("token","other.example",True,"APPLY:mx:other.example")
            req.assert_not_called()
    def test_renewal_far_future_plan_no_write(self):
        with patch("scripts.seus_operations.inventory",return_value=[{"fqdn":"other.example","id":"id","expiresAt":"2099-01-01"}]),patch("scripts.seus_operations.request") as req:
            renew("token","other.example",False,"")
            req.assert_not_called()

if __name__=="__main__":unittest.main()
