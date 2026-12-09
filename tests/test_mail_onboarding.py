import unittest
from unittest.mock import patch
from scripts.mail_onboarding import mx_status,txt_status,check_domain

class OnboardingTests(unittest.TestCase):
    def test_mx(self):
        answers=[{"type":15,"data":"0 mx1.forwardemail.net."},{"type":15,"data":"0 mx2.forwardemail.net."}]
        self.assertEqual(mx_status(answers),"READY")
        self.assertEqual(mx_status(answers[:1]),"REVIEW")
        self.assertEqual(mx_status([]),"MISSING")
        self.assertEqual(mx_status([{"type":15,"data":"bad"}]),"INVALID")
        self.assertEqual(mx_status(answers+[{"type":15,"data":"5 other.example."}]),"REVIEW")
    def test_txt(self):
        self.assertEqual(txt_status([{"type":16,"data":'"forward-email=" "private"'}]),("PRESENT","NONE"))
        self.assertEqual(txt_status([{"type":16,"data":'"forward-email-site-verification=private"'}]),("MISSING","PRESENT"))
    def test_separate_account_and_dns_flags(self):
        mx=[{"type":15,"data":"0 mx1.forwardemail.net."},{"type":15,"data":"0 mx2.forwardemail.net."}]
        with patch("scripts.mail_onboarding.dns_query",side_effect=[mx,[]]):
            self.assertEqual(check_domain("example.org",[]),("NOT_REGISTERED","READY","MISSING","NONE"))

if __name__=="__main__": unittest.main()
