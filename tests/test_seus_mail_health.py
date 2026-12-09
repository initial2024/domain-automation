import unittest
from scripts.seus_mail_health import assess, report


class MailDNSTests(unittest.TestCase):
    def test_mx_ready_and_txt_presence(self):
        rr=[
            {"name":"@","type":"MX","content":"mx1.forwardemail.net","priority":0},
            {"name":"@","type":"MX","content":"mx2.forwardemail.net.","priority":0},
            {"name":"@","type":"TXT","content":"forward-email=PRIVATE_CONTENT"},
        ]
        self.assertEqual(assess("test.example",rr),(2,0,True))

    def test_partial_conflicting_provider(self):
        rr=[
            {"name":"@","type":"MX","content":"mx1.forwardemail.net","priority":0},
            {"name":"@","type":"MX","content":"not-fwd.example","priority":10},
        ]
        self.assertEqual(assess("test.example",rr),(1,1,False))

    def test_report_never_echoes_secrets(self):
        fake={"zones":3,"mx_ready":2,"mx_partial":1,"mx_absent":0,
              "mx_conflict_zones":0,"forwardemail_txt_zones":1,"record_read_errors":0}
        self.assertNotIn("PRIVATE_CONTENT",report(fake))


if __name__=="__main__":
    unittest.main()
