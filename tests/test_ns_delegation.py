import unittest
from scripts.ns_delegation import ns_compare,mx_presence

class DelegationTests(unittest.TestCase):
    def test_ns(self):
        domain="example.org"
        expected={"ns1.example.net","ns2.example.net"}
        records=[{"type":2,"name":"example.org.","data":"NS1.example.net."},
                 {"type":2,"name":"example.org.","data":"ns2.example.net."}]
        self.assertEqual(ns_compare(domain,expected,(0,records)),"MATCH")
        self.assertEqual(ns_compare(domain,expected,(0,records[:1])),"DIFFERENT")
        self.assertEqual(ns_compare(domain,expected,(3,[])),"NXDOMAIN")
        self.assertEqual(ns_compare(domain,expected,(0,[])),"NO_NS_ANSWER")
        self.assertEqual(ns_compare(domain,expected,(None,[])),"QUERY_ERROR")
    def test_mx(self):
        self.assertEqual(mx_presence("example.org",(0,[{"type":15,"name":"example.org.","data":"0 mx.example.net."}])),"PRESENT")
        self.assertEqual(mx_presence("example.org",(2,[])),"DNS_RCODE_2")
        self.assertEqual(mx_presence("example.org",(3,[])),"NXDOMAIN")

if __name__=="__main__":unittest.main()
