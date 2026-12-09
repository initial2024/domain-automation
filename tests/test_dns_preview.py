import os
import unittest
from unittest.mock import patch
from scripts.dns_preview import preview,main

class DNSPreviewTests(unittest.TestCase):
    zone="example.org"
    a={"name":"www","type":"A","content":"192.0.2.1","disabled":False}
    def test_create(self):
        self.assertEqual(preview(self.zone,[],"create","A","www","192.0.2.1")["status"],"CREATE_PREVIEW")
        self.assertEqual(preview(self.zone,[self.a],"create","A","www","192.0.2.1")["status"],"NO_CHANGE")
        self.assertEqual(preview(self.zone,[self.a],"create","A","www","192.0.2.2")["status"],"REVIEW")
    def test_update_delete(self):
        self.assertEqual(preview(self.zone,[self.a],"update","A","www.example.org.","192.0.2.2")["status"],"UPDATE_PREVIEW")
        self.assertEqual(preview(self.zone,[self.a],"delete","A","www")["status"],"DELETE_PREVIEW")
        self.assertEqual(preview(self.zone,[],"delete","A","www")["status"],"NO_CHANGE")
    def test_multiple_or_disabled(self):
        self.assertEqual(preview(self.zone,[self.a,self.a],"delete","A","www")["status"],"REVIEW")
        self.assertEqual(preview(self.zone,[{**self.a,"disabled":True}],"update","A","www","192.0.2.2")["status"],"REVIEW")
    def test_cname_conflict(self):
        self.assertEqual(preview(self.zone,[self.a],"create","CNAME","www","target.example.net")["status"],"REVIEW")
        c={"name":"www","type":"CNAME","content":"target.example.net"}
        self.assertEqual(preview(self.zone,[c],"create","AAAA","www","2001:db8::1")["status"],"REVIEW")
    def test_reject_invalid_values(self):
        for kind,name,value in (("A","www","2001:db8::1"),("AAAA","www","192.0.2.1"),("CNAME","@","target.example.net"),("CNAME","www","www.example.org"),("A","outside.net","192.0.2.1"),("TXT","www","secret")):
            with self.subTest(kind=kind,name=name),self.assertRaises(ValueError):
                preview(self.zone,[],"create",kind,name,value)
    def test_apply_and_hold_never_read(self):
        for env in ({"SEUS_MODE":"apply"},{"SEUS_MODE":"plan","SEUS_TARGET_DOMAIN":"upice.wwxx.uk"}):
            with patch.dict(os.environ,env,clear=True),patch("scripts.dns_preview.read_zone") as read:
                self.assertEqual(main(),2)
                read.assert_not_called()

if __name__=="__main__":unittest.main()
