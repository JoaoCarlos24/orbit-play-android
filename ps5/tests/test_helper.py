import base64
import ctypes
import errno
import zlib
import http.client
import json
import os
import tempfile
import threading
import time
from pathlib import Path
import re
import socket
import struct
import subprocess
import unittest

ROOT=Path(__file__).resolve().parent.parent
PORT=int(os.environ.get('SF_TEST_PORT', '34180'))
HELPER=ROOT/'build'/f'helper-test-{PORT}'


class Blob(ctypes.Structure):
    _fields_=[("present",ctypes.c_int),("size",ctypes.c_int),
              ("mode",ctypes.c_uint),("uid",ctypes.c_uint),("gid",ctypes.c_uint),
              ("data",ctypes.c_ubyte*16384)]
class Snapshot(ctypes.Structure):
    _fields_=[("reg",(ctypes.c_ubyte*65)*25),("files",Blob*2)]
class Journal(ctypes.Structure):
    _fields_=[("magic",ctypes.c_uint),("version",ctypes.c_uint),("state",ctypes.c_uint),
              ("user",ctypes.c_int),("slot",ctypes.c_int),
              ("before",Snapshot),("after",Snapshot),("checksum",ctypes.c_uint)]

class HelperTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.env={**os.environ,"SF_TEST_ROOT":self.temp.name,"SF_TEST_ACCOUNT_SETUP":"1"}
        self.launch()

    def launch(self, **extra):
        self.env.update(extra)
        self.process=subprocess.Popen([str(HELPER)],stdout=subprocess.PIPE,text=True,env=self.env)
        lines=[self.process.stdout.readline() for _ in range(4)]
        self.notification="".join(lines)
        self.code=re.search(r"\b(\d{6})\b",lines[1]).group(1)

    def tearDown(self):
        self.process.terminate();self.process.wait(timeout=3);self.process.stdout.close();self.temp.cleanup()

    def request(self,method,path,headers=None):
        c=http.client.HTTPConnection("127.0.0.1",PORT,timeout=5)
        c.request(method,path,headers={"X-Orbit-Play-Client":"1",**(headers or {})})
        r=c.getresponse();status=r.status;data=r.read();c.close();return status,json.loads(data)

    def unlock(self):
        status,data=self.request("POST","/v1/unlock",{"X-Orbit-Play-Code":self.code})
        self.assertEqual(status,200)
        return {"Authorization":"Bearer "+data["token"]}

    def start_pair(self, auth):
        status,review=self.request('GET','/v1/session',auth)
        headers={**auth,'X-Orbit-Play-Review':review['proof']} if status==200 else auth
        return self.request('POST','/v1/pair',headers)

    def test_health_and_locked_status(self):
        self.assertEqual(self.request("GET","/v1/health"),(200,{"app":"orbit-play","protocol":3,"version":(ROOT.parent/"VERSION").read_text().strip(),"pid":self.process.pid,"setup_available":True,"link":True}))
        self.assertEqual(self.request("GET","/v1/status")[0],401)

    def test_duplicate_launch_reports_collision_and_preserves_running_helper(self):
        auth = self.unlock()
        health = self.request('GET', '/v1/health')
        duplicate = subprocess.run([str(HELPER)], env=self.env,
                                   capture_output=True, text=True, timeout=5)
        self.assertEqual(duplicate.returncode, 1)
        self.assertIn('did not start: its port is already in use', duplicate.stdout)
        self.assertIn('Reinstalling does not stop the old helper', duplicate.stdout)
        self.assertNotIn('Trust this computer with code', duplicate.stdout)
        self.assertEqual(self.request('GET', '/v1/health'), health)
        self.assertEqual(self.request('GET', '/v1/status', auth)[0], 200)

    def test_trust_code_file_follows_the_running_helper(self):
        # For a PS5 without a screen: the same code as the notification, readable from a file.
        code_file=Path(self.temp.name)/'trust-code.txt'
        self.assertEqual(code_file.read_text(),self.code+'\n')
        self.assertEqual(code_file.stat().st_mode & 0o777,0o600)
        self.assertEqual(self.request("POST","/v1/unlock",{"X-Orbit-Play-Code":code_file.read_text().strip()})[0],200)
        # A second helper that can't start leaves the running helper's code alone.
        duplicate=subprocess.run([str(HELPER)],env=self.env,capture_output=True,text=True,timeout=5)
        self.assertEqual(duplicate.returncode,1)
        self.assertEqual(code_file.read_text(),self.code+'\n')
        # A clean exit removes it; the next helper writes its own.
        self.process.terminate();self.process.wait(timeout=3);self.process.stdout.close()
        self.assertFalse(code_file.exists())
        self.launch()
        self.assertEqual(code_file.read_text(),self.code+'\n')
        self.assertEqual(sorted(p.name for p in Path(self.temp.name).glob('trust-code*')),['trust-code.txt'])

    def test_pair_data_is_authenticated_and_little_endian(self):
        auth=self.unlock()
        status,data=self.request("GET","/v1/status",auth)
        self.assertEqual(status,200)
        self.assertEqual(base64.b64decode(data["account_id"]),bytes.fromhex("efcdab9078563412"))
        self.assertEqual(self.start_pair(auth)[0],202)
        self.assertEqual(self.request("GET","/v1/pair")[0],401)
        self.assertEqual(self.start_pair(auth)[0],409)

    def test_origin_rejected_even_with_token(self):
        auth=self.unlock();auth["Origin"]="https://attacker.invalid"
        self.assertEqual(self.request("GET","/v1/status",auth)[0],403)

    def test_bruteforce_limited(self):
        wrong="000000" if self.code!="000000" else "111111"
        for _ in range(5):
            self.assertEqual(self.request("POST","/v1/unlock",{"X-Orbit-Play-Code":wrong})[0],403)
        self.assertEqual(self.request("POST","/v1/unlock",{"X-Orbit-Play-Code":self.code})[0],429)

    def test_duplicate_auth_and_body_framing_rejected(self):
        for suffix in [b"Authorization: x\r\nAuthorization: y\r\n",b"Content-Length: 5\r\n",b"Transfer-Encoding: chunked\r\n"]:
            with socket.create_connection(("127.0.0.1",PORT),timeout=5) as s:
                s.sendall(b"GET /v1/status HTTP/1.1\r\nHost: localhost\r\nX-Orbit-Play-Client: 1\r\n"+suffix+b"\r\n")
                self.assertIn(b"400",s.recv(4096).split(b"\r\n")[0])

    def test_console_code_page_rejects_foreign_host(self):
        self.assertEqual(self.request("GET","/",{"Host":"attacker.invalid"})[0],401)

    def console_page(self):
        c=http.client.HTTPConnection("127.0.0.1",PORT,timeout=5)
        c.request("GET","/")
        r=c.getresponse();status=r.status;body=r.read().decode();c.close()
        self.assertEqual(status,200)
        return body

    def test_local_console_page_and_notification_show_address(self):
        body=self.console_page()
        self.assertIn("<title>Orbit Play</title>",body)
        self.assertNotIn("Smoothflow",body)
        self.assertIn("Orbit Play",self.notification)
        self.assertIn("Console address",body)
        self.assertIn("Trust your computer",body)
        self.assertIn("10.0.0.42",body)
        self.assertIn(self.code,body)
        self.assertIn("PS5 IP: 10.0.0.42",self.notification)
        self.assertNotIn("10.0.0.42",json.dumps(self.request("GET","/v1/health")[1]))

    def test_local_console_page_handles_unavailable_address(self):
        self.restart(SF_TEST_NO_ADDRESS="1")
        body=self.console_page()
        self.assertIn("Local IP unavailable",body)
        self.assertNotIn("10.0.0.42",body)
        self.assertIn(self.code,body)

    def test_console_page_supports_long_addresses_and_rejects_invalid_address_markup(self):
        self.restart(SF_TEST_ADDRESS="255.255.255.255")
        body=self.console_page()
        self.assertIn("class='address long'",body)
        self.assertIn("255.255.255.255",body)
        self.restart(SF_TEST_ADDRESS="<b>bad</b>")
        body=self.console_page()
        self.assertIn("Local IP unavailable",body)
        self.assertNotIn("<b>bad</b>",body)

    def test_console_assets_are_complete_and_restricted_to_the_console_host(self):
        assets=[('/style.css','text/css',ROOT/'web/style.css'),
                ('/assets/orbit-mark.png','image/png',ROOT.parent/'assets/brand/orbit-mark.png'),
                ('/assets/orbit-play-wordmark.png','image/png',ROOT.parent/'assets/brand/orbit-play-wordmark.png'),
                ('/assets/bitpress-background.png','image/png',ROOT.parent/'assets/brand/bitpress-background.png'),
                ('/assets/PixelifySans.ttf','font/ttf',ROOT.parent/'assets/fonts/PixelifySans.ttf')]
        for route,mime,source in assets:
            with self.subTest(route=route):
                c=http.client.HTTPConnection('127.0.0.1',PORT,timeout=5)
                c.request('GET',route)
                r=c.getresponse();body=r.read()
                self.assertEqual(r.status,200)
                self.assertTrue(r.getheader('Content-Type').startswith(mime))
                self.assertEqual(int(r.getheader('Content-Length')),len(body))
                self.assertEqual(body,source.read_bytes())
                csp=r.getheader('Content-Security-Policy')
                self.assertIn("default-src 'none'",csp)
                self.assertIn("img-src 'self'",csp)
                self.assertIn("font-src 'self'",csp)
                self.assertIn("style-src 'self'",csp)
                self.assertNotIn("unsafe-inline",csp)
                c.close()
                for method,host in [('GET','attacker.invalid'),('GET','localhost:'+str(PORT)),('POST','127.0.0.1:'+str(PORT))]:
                    c=http.client.HTTPConnection('127.0.0.1',PORT,timeout=5)
                    c.request(method,route,headers={'Host':host})
                    r=c.getresponse();data=r.read();c.close()
                    self.assertEqual(r.status,403)
                    self.assertNotIn(self.code.encode(),data)
        for route in ['/assets/../index.html','/assets/missing.png','/assets/../../VERSION']:
            self.assertNotEqual(self.request('GET',route)[0],200)

    def test_absent_legacy_voice_preference_does_not_block_preparation(self):
        auth=self.restart(SF_TEST_MISSING_KEY="125882625")
        root=Path(self.temp.name)
        self.assertEqual(self.apply(auth)[0],200)
        self.assertFalse((root/f"key-{125882625+65536}").exists())
        self.assertEqual(self.apply(auth,"restore")[0],200)
        self.assertFalse((root/f"key-{125882625+65536}").exists())

    def test_absent_auto_login_does_not_block_preparation_or_restore(self):
        auth=self.restart(SF_TEST_MISSING_KEY="125830144")
        root=Path(self.temp.name)
        home=root/'home-2a';home.mkdir()
        config=home/'config.dat';original=bytes(range(256))*64
        config.write_bytes(original)
        self.assertEqual(self.apply(auth)[0],200)
        self.assertFalse((root/f"key-{125830144+65536}").exists())
        self.assertEqual(config.read_bytes()[0x48:0x4c],original[0x48:0x4c])
        self.assertEqual(self.apply(auth,'restore')[0],200)
        self.assertFalse((root/f"key-{125830144+65536}").exists())
        self.assertEqual(config.read_bytes(),original)

    def test_existing_auto_login_and_config_preference_are_preserved(self):
        auth=self.unlock();root=Path(self.temp.name)
        key=root/f'key-{125830144+65536}';key.write_bytes((7).to_bytes(4,'little'))
        home=root/'home-2a';home.mkdir()
        config=home/'config.dat';original=bytes(range(256))*64
        config.write_bytes(original)
        self.assertEqual(self.apply(auth)[0],200)
        self.assertEqual(key.read_bytes(),(7).to_bytes(4,'little'))
        self.assertEqual(config.read_bytes()[0x48:0x4c],original[0x48:0x4c])
        self.assertEqual(self.apply(auth,'restore')[0],200)
        self.assertEqual(key.read_bytes(),(7).to_bytes(4,'little'))
        self.assertEqual(config.read_bytes(),original)

    def test_auto_login_read_error_blocks_preparation_without_writes(self):
        auth=self.restart(SF_TEST_READ_ERROR_KEY='125830144')
        self.assertEqual(self.request('GET','/v1/prepare',auth)[1]['code'],'snapshot_failed')
        diagnostic=self.request('GET','/v1/diagnostics',auth)[1]
        self.assertEqual(diagnostic['preparation_key'],125830144)
        self.assertEqual(diagnostic['preparation_native_code'],-77)
        root=Path(self.temp.name)
        self.assertFalse(list(root.glob('key-*')))
        self.assertFalse(list(root.glob('preparation-*')))

    def test_changed_auto_login_after_review_invalidates_confirmation(self):
        auth=self.unlock();proof=self.review(auth)
        key=Path(self.temp.name)/f'key-{125830144+65536}'
        key.write_bytes((9).to_bytes(4,'little'))
        self.assertEqual(self.request('POST','/v1/prepare',proof)[1]['code'],'review_required')
        self.assertEqual(key.read_bytes(),(9).to_bytes(4,'little'))
        self.assertFalse(list(Path(self.temp.name).glob('preparation-*')))

    def test_existing_voice_preference_is_preserved(self):
        auth=self.unlock();root=Path(self.temp.name)
        key=root/f"key-{125882625+65536}"
        key.write_bytes((12345).to_bytes(4,"little"))
        self.assertEqual(self.apply(auth)[0],200)
        self.assertEqual(key.read_bytes(),(12345).to_bytes(4,"little"))
        self.assertEqual(self.apply(auth,"restore")[0],200)
        self.assertEqual(key.read_bytes(),(12345).to_bytes(4,"little"))

    def test_required_account_key_missing_blocks_every_write(self):
        auth=self.restart(SF_TEST_MISSING_KEY="125830656")
        self.assertEqual(self.request("GET","/v1/prepare",auth)[1]["code"],"snapshot_failed")
        diagnostic=self.request("GET","/v1/diagnostics",auth)[1]
        self.assertEqual(diagnostic["preparation_key"],125830656)
        self.assertEqual(diagnostic["preparation_step"],1)
        self.assertEqual(diagnostic["preparation_native_code"],-2146631165)
        root=Path(self.temp.name)
        self.assertFalse(list(root.glob("key-*")))
        self.assertFalse(list(root.glob("preparation-*")))
        self.assertFalse(list(root.glob("home-*")))

    def test_other_error_on_legacy_key_still_blocks_every_write(self):
        auth=self.restart(SF_TEST_READ_ERROR_KEY="125882625")
        self.assertEqual(self.request("GET","/v1/prepare",auth)[1]["code"],"snapshot_failed")
        diagnostic=self.request("GET","/v1/diagnostics",auth)[1]
        self.assertEqual(diagnostic["preparation_key"],125882625)
        self.assertEqual(diagnostic["preparation_native_code"],-77)
        self.assertFalse(list(Path(self.temp.name).glob("preparation-*")))


    def review(self, auth, kind="prepare"):
        status,data=self.request("GET","/v1/"+kind,auth)
        self.assertEqual(status,200,data)
        return {**auth,"X-Orbit-Play-Review":data["proof"]}

    def apply(self, auth, kind="prepare"):
        return self.request("POST","/v1/"+kind,self.review(auth,kind))

    def restart(self, **extra):
        self.process.terminate();self.process.wait(timeout=3);self.process.stdout.close()
        self.launch(**extra)
        return self.unlock()

    def test_prepare_preserves_id_and_other_slots_and_requires_review(self):
        root=Path(self.temp.name); sentinel=root/"key-125830400"
        sentinel.write_bytes(b"untouched-primary-user")
        auth=self.unlock();before=self.request("GET","/v1/status",auth)[1]
        self.assertEqual(self.request("POST","/v1/prepare",auth)[1]["code"],"review_required")
        proof=self.review(auth)
        self.assertEqual(list(root.glob("preparation-*")),[])
        self.assertEqual(self.request("POST","/v1/prepare",proof)[0],200)
        self.assertEqual(self.request("GET","/v1/status",auth)[1]["account_id"],before["account_id"])
        self.assertEqual(sentinel.read_bytes(),b"untouched-primary-user")
        self.assertEqual(self.request("POST","/v1/prepare",proof)[1]["code"],"review_required")
        self.assertEqual(self.request("GET","/v1/prepare",auth)[1]["code"],"already_prepared")
        backup=next(root.glob("preparation-*"));self.assertEqual(backup.stat().st_mode & 0o777,0o600)
        self.assertEqual(self.apply(auth,"restore")[0],200)
        self.assertFalse((root/"home-2a/config.dat").exists())
        self.assertEqual(sentinel.read_bytes(),b"untouched-primary-user")

    def test_new_identity_kept_on_restore(self):
        auth=self.restart(SF_TEST_UNACTIVATED="1")
        before=self.request("GET","/v1/status",auth)[1]
        self.assertFalse(before["activated"])
        self.assertEqual(self.apply(auth)[0],200)
        after=self.request("GET","/v1/status",auth)[1]
        self.assertTrue(after["activated"])
        self.assertEqual(self.apply(auth,"restore")[0],200)
        self.assertEqual(self.request("GET","/v1/status",auth)[1]["account_id"],after["account_id"])

    def test_primary_new_identity_requires_review_and_preserves_other_users(self):
        auth=self.restart(SF_TEST_UNACTIVATED="1",SF_TEST_SLOT="1")
        root=Path(self.temp.name)
        other=root/f"key-{125830400+65536}";other.write_bytes(b"other-id")
        before=self.request("GET","/v1/status",auth)[1]
        self.assertFalse(before["activated"])
        self.assertEqual(self.request("POST","/v1/prepare",auth)[1]["code"],"review_required")
        status,review=self.request("GET","/v1/prepare",auth)
        self.assertEqual(status,200)
        self.assertTrue(review["new_identity"])
        self.assertEqual(review["user_id"],before["user_id"])
        self.assertEqual(review["account_id"],before["account_id"])
        self.assertEqual(list(root.glob("key-*")),[other])
        self.assertEqual(list(root.glob("preparation-*")),[])
        self.assertFalse(self.request("GET","/v1/status",auth)[1]["activated"])
        proof={**auth,"X-Orbit-Play-Review":review["proof"]}
        self.assertEqual(self.request("POST","/v1/prepare",proof)[0],200)
        after=self.request("GET","/v1/status",auth)[1]
        self.assertTrue(after["activated"])
        self.assertEqual(other.read_bytes(),b"other-id")
        backup=next(root.glob("preparation-*"))
        self.assertEqual(backup.stat().st_mode & 0o777,0o600)
        self.assertEqual(self.request("POST","/v1/prepare",proof)[1]["code"],"review_required")
        self.assertEqual(self.apply(auth,"restore")[0],200)
        self.assertEqual(self.request("GET","/v1/status",auth)[1]["account_id"],after["account_id"])
        self.assertEqual(other.read_bytes(),b"other-id")

    def test_preserves_notification_friend_and_related_identity(self):
        auth=self.restart(SF_TEST_IGNORED_WRITE_KEY="125874195")
        root=Path(self.temp.name);home=root/"home-2a";home.mkdir()
        config=home/"config.dat";original=bytes(range(256))*64;config.write_bytes(original)
        fields=[(125830912,0xa4,(17).to_bytes(4,"little")),
                (125831936,0xb4,(136).to_bytes(4,"little")),
                (125874195,0x114c,b"existing-related-id".ljust(65,b"\0"))]
        for key,_,value in fields:(root/f"key-{key+65536}").write_bytes(value)
        self.assertEqual(self.apply(auth)[0],200)
        for key,offset,value in fields:
            self.assertEqual((root/f"key-{key+65536}").read_bytes(),value)
            self.assertEqual(config.read_bytes()[offset:offset+len(value)],original[offset:offset+len(value)])
        self.assertEqual(self.apply(auth,"restore")[0],200)
        self.assertEqual(config.read_bytes(),original)
        for key,_,value in fields:self.assertEqual((root/f"key-{key+65536}").read_bytes(),value)

    def test_setup_never_creates_profile_or_authentication_files(self):
        auth=self.unlock();root=Path(self.temp.name)
        self.assertEqual(self.apply(auth)[0],200)
        self.assertFalse((root/'home-2a/config.dat').exists())
        self.assertFalse((root/'home-2a/np').exists())

    def test_ignored_required_write_stops_before_identity_and_blocks_pairing(self):
        auth=self.restart(SF_TEST_UNACTIVATED="1",SF_TEST_IGNORED_WRITE_KEY="125874183")
        self.assertEqual(self.apply(auth)[1]["code"],"recovery_required")
        diagnostic=self.request("GET","/v1/diagnostics",auth)[1]
        self.assertEqual(diagnostic["preparation_native_code"],-errno.EIO)
        self.assertEqual(diagnostic["preparation_key"],125874183)
        self.assertEqual(diagnostic["preparation_step"],8)
        user=self.request("GET","/v1/status",auth)[1]
        self.assertFalse(user["activated"])
        self.assertTrue(user["preparation_pending"])
        self.assertEqual(self.start_pair(auth)[1]["code"],"recovery_required")
        self.assertEqual(self.apply(auth,"restore")[0],200)
        user=self.request("GET","/v1/status",auth)[1]
        self.assertFalse(user["preparation_pending"])
        self.assertFalse(user["activated"])

    def test_beta5_pending_journal_restores_without_resetting_assigned_id(self):
        # Fixed v2 on-disk ABI: reproduce the three ignored beta.5 registry writes.
        auth=self.restart(SF_TEST_UNACTIVATED="1",SF_TEST_SLOT="1")
        self.assertEqual(self.apply(auth)[0],200)
        identity=self.request("GET","/v1/status",auth)[1]["account_id"]
        root=Path(self.temp.name);backup=next(root.glob("preparation-*"))
        raw=backup.read_bytes();self.assertEqual(len(raw),ctypes.sizeof(Journal))
        j=Journal.from_buffer_copy(raw);j.state=0;j.version=2
        for f in range(2):
            j.after.files[f].present=1;j.after.files[f].size=8192 if not f else 512
            j.after.files[f].mode=0o644;j.after.files[f].uid=os.getuid();j.after.files[f].gid=os.getgid()
        j.after.files[0].data[0x100:0x108]=base64.b64decode(identity)
        for i,offset,value in [(16,0xa4,(-1537).to_bytes(4,"little",signed=True)),
                               (17,0xb4,(136).to_bytes(4,"little")),
                               (24,0x114c,b"legacy-template-id".ljust(65,b"\0"))]:
            j.after.reg[i][:]=value.ljust(65,b"\0")
            j.after.files[0].data[offset:offset+len(value)]=value
        (root/"home-2a/config.dat").write_bytes(bytes(j.after.files[0].data[:j.after.files[0].size]))
        (root/'home-2a/np').mkdir();(root/'home-2a/np/auth.dat').write_bytes(bytes(512))
        original_before=bytes(j.before)
        j.checksum=zlib.crc32(bytes(j)[:Journal.checksum.offset]);backup.write_bytes(bytes(j))
        self.assertTrue(self.request("GET","/v1/status",auth)[1]["preparation_pending"])
        self.assertEqual(self.start_pair(auth)[1]["code"],"recovery_required")
        proof=self.review(auth,"restore")
        self.assertEqual(bytes(Journal.from_buffer_copy(backup.read_bytes()).before),original_before)
        self.assertEqual(self.request("POST","/v1/restore",proof)[0],200)
        user=self.request("GET","/v1/status",auth)[1]
        self.assertFalse(user["preparation_pending"])
        self.assertEqual(user["account_id"],identity)
        self.assertFalse((root/"home-2a/config.dat").exists())
        self.assertEqual(bytes(Journal.from_buffer_copy(backup.read_bytes()).before),original_before)

    def test_switched_user_and_changed_registry_invalidate_review(self):
        auth=self.unlock();proof=self.review(auth);root=Path(self.temp.name)
        (root/"switch-user").touch()
        self.assertEqual(self.request("POST","/v1/prepare",proof)[1]["code"],"user_changed")
        (root/"switch-user").unlink();proof=self.review(auth)
        (root/"key-1098973184").write_bytes((0).to_bytes(4,"little"))
        self.assertEqual(self.request("POST","/v1/prepare",proof)[1]["code"],"review_required")
        self.assertFalse(list(root.glob("preparation-*")))

    def test_partial_write_recovery_survives_restart(self):
        auth=self.restart(SF_TEST_FAIL_WRITE="2")
        self.assertEqual(self.apply(auth)[1]["code"],"recovery_required")
        self.assertEqual(self.request("GET","/v1/diagnostics",auth)[1]["preparation_native_code"],-77)
        self.assertEqual(self.request("GET","/v1/prepare",auth)[1]["code"],"recovery_required")
        auth=self.restart(SF_TEST_FAIL_WRITE="0")
        self.assertEqual(self.apply(auth,"restore")[0],200)
        self.assertFalse((Path(self.temp.name)/"home-2a/config.dat").exists())
        self.assertEqual(self.apply(auth)[0],200)

    def test_restore_refuses_later_changes_and_corrupt_backup(self):
        auth=self.unlock();self.assertEqual(self.apply(auth)[0],200);root=Path(self.temp.name)
        (root/f"key-{125874183+65536}").write_bytes(b"other-env".ljust(17,b"\0"))
        self.assertEqual(self.request("GET","/v1/restore",auth)[1]["code"],"restore_conflict")
        backup=next(root.glob("preparation-*"));backup.write_bytes(b"broken")
        self.assertEqual(self.request("GET","/v1/restore",auth)[1]["code"],"backup_invalid")
        self.assertEqual((root/f"key-{125874183+65536}").read_bytes(),b"other-env".ljust(17,b"\0"))

    def test_snapshot_refuses_symlink_and_pairing_blocks_preparation(self):
        auth=self.unlock();root=Path(self.temp.name);home=root/"home-2a";home.mkdir()
        (home/"config.dat").symlink_to(root/"outside")
        self.assertEqual(self.request("GET","/v1/prepare",auth)[1]["code"],"snapshot_failed")
        self.assertFalse((root/"outside").exists())
        self.assertEqual(self.start_pair(auth)[0],202)
        self.assertEqual(self.request("GET","/v1/prepare",auth)[1]["code"],"busy")
        self.assertEqual(self.request("POST","/v1/cancel",auth)[0],202)
        for _ in range(30):
            state=self.request("GET","/v1/diagnostics",auth)[1]["pair_state"]
            if state==6:break
            time.sleep(.05)
        self.assertEqual(state,6)

    def test_native_diagnostics_are_authenticated_and_redacted(self):
        auth=self.restart(SF_TEST_NATIVE_ERROR="-1234")
        self.start_pair(auth)
        for _ in range(30):
            data=self.request("GET","/v1/diagnostics",auth)[1]
            if data["pair_state"]==4:break
            time.sleep(.02)
        self.assertEqual(data["native_code"],-1234)
        self.assertEqual(set(data),{"protocol","pair_state","native_code","preparation_native_code","preparation_key","preparation_step","live_native_code","live_step","live_pending"})
        self.assertEqual(self.request("GET","/v1/diagnostics")[0],401)

    def test_cancel_racing_native_rejection_preserves_failure(self):
        auth=self.restart(SF_TEST_CONFIRM_ERROR='-2130964415')
        self.start_pair(auth)
        entered=Path(self.temp.name)/'confirm-entered'
        for _ in range(100):
            if entered.exists():break
            time.sleep(.01)
        self.assertTrue(entered.exists())
        self.request('POST','/v1/cancel',auth)
        (Path(self.temp.name)/'confirm-release').touch()
        for _ in range(100):
            data=self.request('GET','/v1/diagnostics',auth)[1]
            if data['pair_state']==4:break
            time.sleep(.01)
        self.assertEqual(data['pair_state'],4)
        self.assertEqual(data['native_code'],-2130964415)

    def test_crash_after_identity_write_recovers_without_resetting_id(self):
        auth=self.restart(SF_TEST_UNACTIVATED="1",SF_TEST_CRASH_WRITE_KEY="125830400")
        proof=self.review(auth)
        with self.assertRaises((http.client.RemoteDisconnected,OSError)):
            self.request("POST","/v1/prepare",proof)
        self.assertEqual(self.process.wait(timeout=3),86)
        auth=self.restart(SF_TEST_CRASH_WRITE_KEY="0")
        user=self.request("GET","/v1/status",auth)[1]
        self.assertTrue(user["activated"])
        self.assertEqual(self.request("GET","/v1/prepare",auth)[1]["code"],"recovery_required")
        self.assertEqual(self.apply(auth,"restore")[0],200)
        self.assertEqual(self.request("GET","/v1/status",auth)[1]["account_id"],user["account_id"])

    def test_existing_file_bytes_and_permissions_are_restored(self):
        root=Path(self.temp.name);home=root/"home-2a";home.mkdir();np=home/"np";np.mkdir()
        config=home/"config.dat";config.write_bytes(bytes(range(256))*32);config.chmod(0o640)
        authfile=np/"auth.dat";authfile.write_bytes(b"existing private auth");authfile.chmod(0o600)
        before=[(p.read_bytes(),p.stat().st_mode&0o777,p.stat().st_uid,p.stat().st_gid) for p in (config,authfile)]
        auth=self.unlock();self.assertEqual(self.apply(auth)[0],200)
        self.assertEqual(self.apply(auth,"restore")[0],200)
        after=[(p.read_bytes(),p.stat().st_mode&0o777,p.stat().st_uid,p.stat().st_gid) for p in (config,authfile)]
        self.assertEqual(before,after)

    def test_setup_changes_only_account_fields_in_existing_config(self):
        root=Path(self.temp.name);home=root/'home-2a';home.mkdir()
        original=bytearray(bytes(range(256))*64)
        original[4:21]=b'Local player\0'.ljust(17,b'\0')
        original[0x100:0x108]=bytes.fromhex('efcdab9078563412')
        config=home/'config.dat';config.write_bytes(original)
        preferences={125831424:71,125832704:0x13600000,125833216:83}
        for key,value in preferences.items():
            (root/f'key-{key+65536}').write_bytes(value.to_bytes(4,'little'))
        auth=self.unlock();self.assertEqual(self.apply(auth)[0],200)
        after=config.read_bytes()
        self.assertEqual(len(after),len(original))
        self.assertEqual(after[4:21],original[4:21])
        self.assertEqual(after,original) # No configuration byte is owned by activation.
        for key,value in preferences.items():
            self.assertEqual((root/f'key-{key+65536}').read_bytes(),value.to_bytes(4,'little'))
        self.assertEqual(self.apply(auth,'restore')[0],200)
        self.assertEqual(config.read_bytes(),original)

    def test_unknown_profile_layout_is_not_interpreted_or_replaced(self):
        root=Path(self.temp.name);home=root/'home-2a';home.mkdir()
        config=home/'config.dat';config.write_bytes(b'unknown profile layout')
        auth=self.unlock()
        self.assertEqual(self.apply(auth)[0],200)
        self.assertEqual(config.read_bytes(),b'unknown profile layout')
        self.assertEqual(self.apply(auth,'restore')[0],200)
        self.assertEqual(config.read_bytes(),b'unknown profile layout')

    def test_disabled_setup_cannot_write_even_with_forged_review(self):
        auth=self.restart(SF_TEST_ACCOUNT_SETUP='0',SF_TEST_UNACTIVATED='1')
        root=Path(self.temp.name)
        before=self.request('GET','/v1/status',auth)[1]
        self.assertFalse(self.request('GET','/v1/health')[1]['setup_available'])
        for method in ('GET','POST'):
            headers={**auth,'X-Orbit-Play-Review':'a'*64}
            result,data=self.request(method,'/v1/prepare',headers)
            self.assertEqual((result,data['code']),(409,'setup_unavailable'))
        self.assertEqual(self.request('GET','/v1/status',auth)[1],before)
        self.assertFalse(list(root.glob('key-*')))
        self.assertFalse(list(root.glob('preparation-*')))
        self.assertFalse(list(root.glob('home-*')))
        self.assertEqual(self.request('GET','/v1/restore',auth)[1]['code'],'no_backup')

    def test_setup_preserves_age_and_account_restrictions(self):
        root=Path(self.temp.name);home=root/'home-2a';home.mkdir()
        original=bytearray(bytes(range(256))*64)
        config=home/'config.dat';config.write_bytes(original)
        fields=[(125874194,0x1f4,(-1).to_bytes(4,'little',signed=True)),
                (125874185,0x1f8,(1).to_bytes(4,'little')),
                (125874186,0x1fc,(0).to_bytes(4,'little')),
                (125874193,0x1141,b'2018-03-04\0')]
        for key,_,value in fields:(root/f'key-{key+65536}').write_bytes(value)
        auth=self.unlock();self.assertEqual(self.apply(auth)[0],200)
        for key,offset,value in fields:
            self.assertEqual((root/f'key-{key+65536}').read_bytes(),value)
            self.assertEqual(config.read_bytes()[offset:offset+len(value)],original[offset:offset+len(value)])
        self.assertEqual(self.apply(auth,'restore')[0],200)
        self.assertEqual(config.read_bytes(),original)

    def test_registry_only_activation_preserves_flags_and_all_unrelated_fields(self):
        auth=self.restart(SF_TEST_UNACTIVATED='1');root=Path(self.temp.name)
        flags=root/f'key-{125831168+65536}';flags.write_bytes((0x10000).to_bytes(4,'little'))
        self.assertEqual(self.apply(auth)[0],200)
        self.assertEqual(int.from_bytes(flags.read_bytes(),'little'),0x11002)
        changed={int(p.name[4:])-65536 for p in root.glob('key-*')}
        self.assertEqual(changed,{125830400,125874183,125831168})
        self.assertFalse((root/'home-2a/config.dat').exists())
        self.assertFalse((root/'home-2a/np/auth.dat').exists())

    def test_restore_preserves_later_profile_activity_and_is_restartable(self):
        auth=self.restart(SF_TEST_UNACTIVATED='1');root=Path(self.temp.name)
        flags=root/f'key-{125831168+65536}';flags.write_bytes((0x10000).to_bytes(4,'little'))
        self.assertEqual(self.apply(auth)[0],200)
        identity=self.request('GET','/v1/status',auth)[1]['account_id']
        flags.write_bytes((0x19002).to_bytes(4,'little')) # Unrelated console flag.
        order=root/f'key-{125831424+65536}';order.write_bytes((42).to_bytes(4,'little'))
        config=root/'home-2a/config.dat';config.write_bytes(b'console-persisted-profile')
        auth=self.restart(SF_TEST_CRASH_WRITE_KEY='125831168')
        proof=self.review(auth,'restore')
        with self.assertRaises((http.client.RemoteDisconnected,OSError)):
            self.request('POST','/v1/restore',proof)
        self.assertEqual(self.process.wait(timeout=3),86)
        auth=self.restart(SF_TEST_CRASH_WRITE_KEY='0')
        self.assertTrue(self.request('GET','/v1/status',auth)[1]['preparation_pending'])
        self.assertEqual(self.apply(auth,'restore')[0],200)
        self.assertEqual(int.from_bytes(flags.read_bytes(),'little'),0x18000)
        self.assertEqual(int.from_bytes(order.read_bytes(),'little'),42)
        self.assertEqual(config.read_bytes(),b'console-persisted-profile')
        self.assertEqual(self.request('GET','/v1/status',auth)[1]['account_id'],identity)

    def test_crash_recovery_at_every_changed_registry_field(self):
        for failed_key in (125859841,125874183,125831168,125830400):
            with self.subTest(key=failed_key):
                auth=self.restart(SF_TEST_UNACTIVATED='1',SF_TEST_CRASH_WRITE_KEY='0')
                root=Path(self.temp.name)
                for p in root.glob('key-*'):p.unlink()
                for p in root.glob('preparation-*'):p.unlink()
                (root/f'key-{125859841+65536}').write_bytes(bytes(4))
                auth=self.restart(SF_TEST_CRASH_WRITE_KEY=str(failed_key))
                with self.assertRaises((http.client.RemoteDisconnected,OSError)):
                    self.request('POST','/v1/prepare',self.review(auth))
                self.assertEqual(self.process.wait(timeout=3),86)
                auth=self.restart(SF_TEST_CRASH_WRITE_KEY='0')
                identity=self.request('GET','/v1/status',auth)[1]['account_id']
                self.assertEqual(self.apply(auth,'restore')[0],200)
                user=self.request('GET','/v1/status',auth)[1]
                self.assertFalse(user['preparation_pending'])
                self.assertEqual(user['account_id'],identity)
                self.assertEqual((root/f'key-{125859841+65536}').read_bytes(),bytes(4))
                self.assertFalse((root/'home-2a/config.dat').exists())

    def test_legacy_restore_merges_profile_activity_and_keeps_identity_in_config(self):
        auth=self.restart(SF_TEST_UNACTIVATED='1');root=Path(self.temp.name)
        self.assertEqual(self.apply(auth)[0],200)
        identity=base64.b64decode(self.request('GET','/v1/status',auth)[1]['account_id'])
        backup=next(root.glob('preparation-*'));j=Journal.from_buffer_copy(backup.read_bytes())
        j.version=2;j.state=1
        for snap in (j.before,j.after):
            for f in range(2):
                blob=snap.files[f];blob.present=1;blob.size=8192 if not f else 512
                blob.mode=0o644;blob.uid=os.getuid();blob.gid=os.getgid()
        j.after.files[0].data[0x100:0x108]=identity
        j.after.files[0].data[0x1f8]=2
        original_before=bytes(j.before)
        j.checksum=zlib.crc32(bytes(j)[:Journal.checksum.offset]);backup.write_bytes(bytes(j))
        config=root/'home-2a/config.dat';data=bytearray(j.after.files[0].data[:8192]);data[0x4c]=42
        config.write_bytes(data);(root/'home-2a/np').mkdir();(root/'home-2a/np/auth.dat').write_bytes(bytes(512))
        auth=self.restart(SF_TEST_CRASH_WRITE_KEY='125874183')
        with self.assertRaises((http.client.RemoteDisconnected,OSError)):
            self.request('POST','/v1/restore',self.review(auth,'restore'))
        self.assertEqual(self.process.wait(timeout=3),86)
        auth=self.restart(SF_TEST_CRASH_WRITE_KEY='0')
        self.assertEqual(self.apply(auth,'restore')[0],200)
        after=config.read_bytes()
        self.assertEqual(after[0x100:0x108],identity)
        self.assertEqual(after[0x4c],42)
        self.assertEqual(after[0x1f8],0)
        self.assertEqual(bytes(Journal.from_buffer_copy(backup.read_bytes()).before),original_before)

    def wait_marker(self, name):
        marker=Path(self.temp.name)/name
        deadline=time.monotonic()+3
        while not marker.exists() and time.monotonic()<deadline:time.sleep(.01)
        self.assertTrue(marker.exists(),name)

    def wait_pair_terminal(self, auth):
        deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            data=self.request('GET','/v1/diagnostics',auth)[1]
            if data['pair_state'] not in (1,2):return data
            time.sleep(.01)
        self.fail('Pair worker did not finish')

    def test_cancel_during_initialization_never_generates_or_exposes_a_pin(self):
        auth=self.restart(SF_TEST_HOLD_INIT='1')
        self.assertEqual(self.start_pair(auth)[0],202)
        self.wait_marker('init-entered')
        status,data=self.request('GET','/v1/pair',auth)
        self.assertEqual((status,data['state']),(200,'preparing'))
        self.assertNotIn('pin',data)
        self.assertEqual(self.request('POST','/v1/cancel',auth)[0],202)
        (Path(self.temp.name)/'init-release').touch()
        self.assertEqual(self.wait_pair_terminal(auth)['pair_state'],6)
        self.assertFalse((Path(self.temp.name)/'pair-generated').exists())
        self.assertEqual(self.request('GET','/v1/pair',auth)[1]['code'],'expired')

    def test_user_switch_during_initialization_cannot_generate_for_the_other_user(self):
        auth=self.restart(SF_TEST_HOLD_INIT='1')
        self.start_pair(auth);self.wait_marker('init-entered')
        root=Path(self.temp.name);(root/'switch-user').touch()
        self.assertEqual(self.request('GET','/v1/pair',auth)[1]['code'],'user_changed')
        (root/'init-release').touch()
        self.assertEqual(self.wait_pair_terminal(auth)['pair_state'],4)
        self.assertFalse((root/'pair-generated').exists())
        self.assertEqual(self.request('GET','/v1/pair',auth)[1]['code'],'user_changed')

    def test_native_state_four_failure_is_not_left_waiting_for_120_seconds(self):
        auth=self.restart(SF_TEST_CONFIRM_ERROR='-1234',SF_TEST_CONFIRM_STATE='4')
        self.start_pair(auth);self.wait_marker('confirm-entered')
        (Path(self.temp.name)/'confirm-release').touch()
        diagnostic=self.wait_pair_terminal(auth)
        self.assertEqual((diagnostic['pair_state'],diagnostic['native_code']),(4,-1234))
        self.assertEqual(self.request('GET','/v1/pair',auth)[1]['code'],'native_error')

    def test_confirm_call_error_takes_precedence_over_output_parameters(self):
        auth=self.restart(SF_TEST_CONFIRM_ERROR='-1234',SF_TEST_CONFIRM_RETURN_ERROR='-4321')
        self.start_pair(auth);self.wait_marker('confirm-entered')
        (Path(self.temp.name)/'confirm-release').touch()
        diagnostic=self.wait_pair_terminal(auth)
        self.assertEqual((diagnostic['pair_state'],diagnostic['native_code']),(4,-4321))

    def session_review(self, auth):
        code,review=self.request('GET','/v1/session',auth)
        self.assertEqual(code,200)
        return {**auth,'X-Orbit-Play-Review':review['proof']}

    def test_live_session_requires_identity_review_and_releases_idempotently(self):
        auth=self.unlock()
        self.assertEqual(self.request('POST','/v1/session',auth)[1]['code'],'session_expired')
        self.assertEqual(self.request('POST','/v1/pair',auth)[1]['code'],'session_expired')
        lease=self.session_review(auth)
        self.assertEqual(self.request('POST','/v1/session',lease)[0],200)
        self.assertTrue((Path(self.temp.name)/'live-begun').exists())
        self.assertEqual(self.request('GET','/v1/session',auth)[1]['code'],'busy')
        self.assertEqual(self.request('GET','/v1/prepare',auth)[1]['code'],'busy')
        self.assertEqual(self.request('POST','/v1/pair',lease)[1]['code'],'busy')
        self.assertEqual(self.request('POST','/v1/session/end',auth)[1]['code'],'session_expired')
        self.assertFalse((Path(self.temp.name)/'live-restored').exists())
        self.assertEqual(self.request('POST','/v1/session',lease)[0],200)
        for _ in range(2):self.assertEqual(self.request('POST','/v1/session/end',lease)[0],200)
        self.assertTrue((Path(self.temp.name)/'live-restored').exists())
        self.assertFalse(self.request('GET','/v1/diagnostics',auth)[1]['live_pending'])

    def test_a_trusted_computer_stops_the_helper_for_a_replacement_but_never_mid_stream(self):
        self.assertEqual(self.request('POST','/v1/quit'),(401,{'code':'locked'}))
        auth=self.unlock();lease=self.session_review(auth)
        self.assertEqual(self.request('POST','/v1/session',lease)[0],200)
        self.assertEqual(self.request('POST','/v1/quit',auth),(409,{'code':'streaming'}))
        self.assertIsNone(self.process.poll())
        self.assertEqual(self.request('POST','/v1/session/end',lease)[0],200)
        self.assertEqual(self.request('POST','/v1/quit',auth),(202,{'state':'stopping'}))
        self.assertEqual(self.process.wait(timeout=3),0)
        self.assertTrue((Path(self.temp.name)/'live-restored').exists())

    def test_user_change_between_review_and_apply_never_mutates_other_profile(self):
        auth=self.unlock();lease=self.session_review(auth)
        (Path(self.temp.name)/'switch-user').touch()
        for endpoint in ('/v1/session','/v1/pair'):
            self.assertEqual(self.request('POST',endpoint,lease)[1]['code'],'session_expired')
        self.assertFalse((Path(self.temp.name)/'live-begun').exists())

    def test_missing_heartbeat_restores_without_another_request(self):
        auth=self.unlock();lease=self.session_review(auth)
        self.request('POST','/v1/session',lease)
        self.wait_marker('live-restored')
        self.assertFalse(self.request('GET','/v1/diagnostics',auth)[1]['live_pending'])
        self.assertEqual(self.request('POST','/v1/session',lease)[1]['code'],'session_expired')

    def test_live_session_continues_while_another_user_plays_in_the_foreground(self):
        # Someone else logs in on the PS5 with their own controller: the stream's user
        # is still logged in, so the stream keeps going, as with the PS5's Remote Play.
        auth=self.unlock();lease=self.session_review(auth)
        self.request('POST','/v1/session',lease)
        (Path(self.temp.name)/'switch-user').touch()
        time.sleep(1.5)  # the helper checks the stream's user every second
        self.assertFalse((Path(self.temp.name)/'live-restored').exists())
        self.assertEqual(self.request('POST','/v1/session',lease),(200,{'state':'active','renew_after':10,'live_repair':True,'live_mode':'full'}))
        self.assertEqual(self.request('POST','/v1/session/end',lease)[0],200)
        self.assertTrue((Path(self.temp.name)/'live-restored').exists())

    def test_logging_out_the_streams_user_restores_the_live_session(self):
        auth=self.unlock();lease=self.session_review(auth)
        self.request('POST','/v1/session',lease)
        (Path(self.temp.name)/'logout-user').touch()
        self.wait_marker('live-restored')
        self.assertEqual(self.request('POST','/v1/session',lease)[1]['code'],'session_expired')
        self.assertEqual(self.request('POST','/v1/session/end',lease)[0],200)

    def test_failed_live_restore_blocks_more_writes(self):
        auth=self.restart(SF_TEST_LIVE_RESTORE_FAIL='1');lease=self.session_review(auth)
        self.request('POST','/v1/session',lease)
        self.assertEqual(self.request('POST','/v1/session/end',lease)[1]['code'],'live_recovery')
        self.assertEqual(self.request('GET','/v1/session',auth)[1]['code'],'live_recovery')
        self.assertEqual(self.request('POST','/v1/pair',lease)[1]['code'],'live_recovery')
        self.assertTrue(self.request('GET','/v1/diagnostics',auth)[1]['live_pending'])

    def test_status_reports_firmware(self):
        auth=self.unlock()
        self.assertEqual(self.request('GET','/v1/status',auth)[1]['firmware'],'13.60')
        auth=self.restart(SF_TEST_FIRMWARE='12.40')
        self.assertEqual(self.request('GET','/v1/status',auth)[1]['firmware'],'12.40')

    def test_unsupported_live_repair_continues_without_owning_state(self):
        auth=self.restart(SF_TEST_LIVE_UNSUPPORTED='1',SF_TEST_FIRMWARE='12.40');lease=self.session_review(auth)
        self.assertEqual(self.request('POST','/v1/session',lease),(200,{'state':'active','renew_after':10,'live_repair':False}))
        # Renewal keeps the lease without retrying the repair or claiming ownership.
        self.assertEqual(self.request('POST','/v1/session',lease)[1]['live_repair'],False)
        self.assertEqual(self.request('GET','/v1/session',auth)[1]['code'],'busy')
        # Without the repair's pending state, the active stream alone must block account changes.
        for method,path in (('GET','/v1/prepare'),('POST','/v1/prepare'),('GET','/v1/restore'),('POST','/v1/restore')):
            self.assertEqual(self.request(method,path,auth)[1]['code'],'busy',path)
        self.assertFalse(self.request('GET','/v1/diagnostics',auth)[1]['live_pending'])
        self.assertEqual(self.request('POST','/v1/session/end',lease)[0],200)
        lease=self.session_review(auth)
        self.assertEqual(self.request('POST','/v1/pair',lease),(202,{'state':'preparing','live_repair':False}))
        self.assertFalse((Path(self.temp.name)/'live-begun').exists())

    def test_supported_live_repair_is_reported(self):
        auth=self.unlock();lease=self.session_review(auth)
        self.assertEqual(self.request('POST','/v1/session',lease)[1]['live_repair'],True)
        self.assertEqual(self.request('POST','/v1/session/end',lease)[0],200)
        lease=self.session_review(auth)
        self.assertEqual(self.request('POST','/v1/pair',lease),(202,{'state':'preparing','live_repair':True,'live_mode':'full'}))

    def test_other_firmware_gets_the_remote_play_permission_alone(self):
        auth=self.restart(SF_TEST_LIVE_PERMISSION_ONLY='1',SF_TEST_FIRMWARE='12.70');lease=self.session_review(auth)
        active={'state':'active','renew_after':10,'live_repair':True,'live_mode':'permission'}
        self.assertEqual(self.request('POST','/v1/session',lease),(200,active))
        self.assertEqual(self.request('POST','/v1/session',lease),(200,active))   # a renewal says the same
        self.assertTrue((Path(self.temp.name)/'live-begun').exists())
        self.assertTrue(self.request('GET','/v1/diagnostics',auth)[1]['live_pending'])
        self.assertRegex(self.wait_log('stream started'),r'^stream started \(Remote Play permission on, the rest as the PS5 has it, \d+ ms\)$')
        # Ending the stream puts it back, as the whole repair does.
        self.assertEqual(self.request('POST','/v1/session/end',lease)[0],200)
        self.assertTrue((Path(self.temp.name)/'live-restored').exists())
        self.assertFalse(self.request('GET','/v1/diagnostics',auth)[1]['live_pending'])
        lease=self.session_review(auth)
        self.assertEqual(self.request('POST','/v1/pair',lease),(202,{'state':'preparing','live_repair':True,'live_mode':'permission'}))
        self.wait_log('pairing started (Remote Play permission on, the rest as the PS5 has it)')

    # Start a game from the computer, and turn the PS5 off when done.

    def title(self, folder, title_id, param=None, sfo=None, where=None):
        """An installed title's folder, with its param file where the console keeps one."""
        root=Path(self.temp.name)
        (root/folder/title_id).mkdir(parents=True,exist_ok=True)
        target=root/(where or folder)/title_id
        if where is None and (param is not None or sfo is not None):target=target/'sce_sys'
        target.mkdir(parents=True,exist_ok=True)
        if param is not None:(target/'param.json').write_bytes(param if isinstance(param,bytes) else json.dumps(param).encode())
        if sfo is not None:
            key=b'TITLE\0';data=sfo.encode()+b'\0'
            (target/'param.sfo').write_bytes(b'\0PSF'+struct.pack('<IIII',0x101,36,36+len(key),1)
                                             +struct.pack('<HHIII',0,0x0204,len(data),len(data),0)+key+data)

    def names(self, **titles):
        return {'localizedParameters':{'defaultLanguage':next(iter(titles)).replace('_','-'),
                                       **{language.replace('_','-'):{'titleName':name} for language,name in titles.items()}}}

    def test_games_lists_installed_titles_with_their_names(self):
        self.title('user/app','PPSA01234',self.names(ja_JP='アストロ "Bot"\n',en_US='Astro'),where='user/appmeta')
        self.title('mnt/ext0/user/app','CUSA00001',sfo='Old Game')
        self.title('user/app','PPSA09999')                                            # no param file: its title ID
        self.title('user/appmeta','PPSA07777',self.names(en_US='Mounted Game'),where='user/appmeta')   # known to the console by its information alone
        self.title('user/appmeta','PPSA06666')                                        # information folder without a name
        self.title('user/app','ORPL00001',self.names(en_US='Orbit Play'))             # this helper's own icon
        self.title('user/app','PPSA04444',b'{"localizedParameters":',where='user/appmeta')   # cut short
        self.title('user/app','PPSA03333',b'{"x":[1,{"a":"}"}],"localizedParameters":{"en-US":{"titleName":"Caf\\u00e9 \\ud83c\\udfae \\\\ ok"},"defaultLanguage":"fr-FR"}}',where='user/appmeta')
        self.title('user/app','PPSA02222',b'{"localizedParameters":{"defaultLanguage":"en-US","en-US":{"titleName":"Bad \xff name"}}}',where='user/appmeta')
        self.title('mnt/ext1/ps5/user/app','PPSA01234',self.names(en_US='Listed once'))
        root=Path(self.temp.name)
        for odd in ('not-a-title','PPSA0123','ppsa07070','PPSA012345'):(root/'user/app'/odd).mkdir()
        (root/'user/app/PPSA05555').write_text('a file, not a folder')
        self.assertEqual(self.request('GET','/v1/games')[1],{'code':'locked'})
        code,body=self.request('GET','/v1/games',self.unlock())
        self.assertEqual(code,200)
        self.assertEqual(sorted((g['id'],g['name'],g['platform']) for g in body['games']),[
            ('CUSA00001','Old Game','ps4'),('PPSA01234','アストロ "Bot"','ps5'),('PPSA02222','Bad','ps5'),
            ('PPSA03333','Café 🎮 \\ ok','ps5'),('PPSA04444','PPSA04444','ps5'),('PPSA07777','Mounted Game','ps5'),
            ('PPSA09999','PPSA09999','ps5')])

    def test_games_list_is_empty_without_app_folders(self):
        self.assertEqual(self.request('GET','/v1/games',self.unlock()),(200,{'games':[]}))

    def test_a_game_starts_only_for_the_running_stream_and_only_from_the_list(self):
        self.title('user/app','PPSA01234',self.names(en_US='Astro'),where='user/appmeta')
        self.title('user/app','ORPL00001',self.names(en_US='Orbit Play'))
        auth=self.unlock();launched=Path(self.temp.name)/'game-launched'
        # No stream: nothing starts, with or without a review that was never used for one.
        self.assertEqual(self.request('POST','/v1/games/PPSA01234/launch',auth),(409,{'code':'session_expired'}))
        lease=self.session_review(auth)
        self.assertEqual(self.request('POST','/v1/games/PPSA01234/launch',lease),(409,{'code':'session_expired'}))
        self.assertEqual(self.request('POST','/v1/session',lease)[0],200)
        for path,answer in (('/v1/games/PPSA00000/launch',(404,{'code':'game'})),('/v1/games/ORPL00001/launch',(404,{'code':'game'})),
                            ('/v1/games/ppsa01234/launch',(404,{'code':'game'})),('/v1/games/PPSA01234/start',(404,{'code':'route'})),
                            ('/v1/games/PPSA01234',(404,{'code':'route'})),('/v1/games/PPSA012345/launch',(404,{'code':'route'}))):
            self.assertEqual(self.request('POST',path,lease),answer,path)
        self.assertEqual(self.request('POST','/v1/games/PPSA01234/launch',{**auth,'X-Orbit-Play-Review':'0'*64}),(409,{'code':'session_expired'}))
        self.assertFalse(launched.exists())
        self.assertEqual(self.request('POST','/v1/games/PPSA01234/launch',lease),(200,{'state':'started'}))
        self.assertEqual(launched.read_text(),'PPSA01234 42\n')
        self.wait_log('a game was started for the stream')
        # Someone else in the foreground: their screen is not taken over.
        (Path(self.temp.name)/'switch-user').touch()
        self.assertEqual(self.request('POST','/v1/games/PPSA01234/launch',lease),(409,{'code':'session_expired'}))
        self.assertEqual(launched.read_text(),'PPSA01234 42\n')

    def test_a_game_the_console_refuses_is_reported_and_logged(self):
        self.title('user/app','PPSA01234')
        auth=self.restart(SF_TEST_GAME_ERROR='-2137456');lease=self.session_review(auth)
        self.assertEqual(self.request('POST','/v1/session',lease)[0],200)
        self.assertEqual(self.request('POST','/v1/games/PPSA01234/launch',lease),(409,{'code':'game_failed'}))
        self.assertEqual(self.wait_log('a game could not'),'a game could not be started for the stream (code -2137456)')
        # The stream itself goes on.
        self.assertEqual(self.request('POST','/v1/session',lease)[0],200)

    def test_the_ps5_turns_off_for_a_trusted_computer_but_never_under_a_stream(self):
        off=Path(self.temp.name)/'power-off'
        self.assertEqual(self.request('POST','/v1/power/off')[1],{'code':'locked'})
        auth=self.unlock();lease=self.session_review(auth)
        self.assertEqual(self.request('POST','/v1/session',lease)[0],200)
        self.assertEqual(self.request('POST','/v1/power/off',auth),(409,{'code':'streaming'}))
        self.assertEqual(self.request('POST','/v1/session/end',lease)[0],200)
        self.assertFalse(off.exists())
        self.assertEqual(self.request('POST','/v1/power/off',auth),(202,{'state':'turning_off'}))
        self.assertTrue(off.exists())
        self.wait_log('turning the PS5 off for the computer')
        auth=self.restart(SF_TEST_POWER_ERROR='-5')
        self.assertEqual(self.request('POST','/v1/power/off',auth),(409,{'code':'power_failed'}))
        self.assertEqual(self.wait_log('could not be turned off'),'the PS5 could not be turned off (code -5)')

    def test_live_repair_failure_stops_pairing_and_playback(self):
        auth=self.restart(SF_TEST_LIVE_FAIL='1')
        for endpoint in ('/v1/session','/v1/pair'):
            lease=self.session_review(auth)
            self.assertEqual(self.request('POST',endpoint,lease)[1]['code'],'live_failed')
        self.assertFalse(self.request('GET','/v1/diagnostics',auth)[1]['live_pending'])

    def test_sigterm_restores_live_session_before_exiting(self):
        auth=self.unlock();lease=self.session_review(auth)
        self.request('POST','/v1/session',lease)
        self.process.terminate();self.process.wait(timeout=3)
        self.assertTrue((Path(self.temp.name)/'live-restored').exists())

    def log_lines(self):
        # helper.log and the file before it: each line is a time, then fixed words and numbers.
        root=Path(self.temp.name);lines=[]
        for name in ('helper.log.1','helper.log'):
            if (root/name).exists():lines+=(root/name).read_text().splitlines()
        for line in lines:self.assertRegex(line,r'^\[\d{1,12}\] [A-Za-z0-9 .,:;()_+-]{1,200}$')
        return [line.split('] ',1)[1] for line in lines]

    def wait_log(self, text):
        deadline=time.monotonic()+4
        while time.monotonic()<deadline:
            found=[line for line in self.log_lines() if text in line]
            if found:return found[-1]
            time.sleep(.02)
        self.fail(f'no log line with {text!r}: {self.log_lines()}')

    def test_log_explains_a_stream_from_start_to_stop_and_survives_a_restart(self):
        version=(ROOT.parent/'VERSION').read_text().strip()
        auth=self.unlock();lease=self.session_review(auth)
        self.assertEqual(self.request('POST','/v1/session',lease)[0],200)
        self.assertEqual(self.request('POST','/v1/session',lease)[0],200)   # a renewal adds no line
        self.assertEqual(self.request('POST','/v1/session/end',lease)[0],200)
        self.assertEqual(self.request('POST','/v1/session/end',lease)[0],200)   # nor does a second release
        auth=self.restart()
        lines=self.log_lines()
        self.assertEqual(lines[0],f'started {version} on firmware 13.60')
        self.assertEqual(lines[1],'trust code: a computer was trusted')
        self.assertRegex(lines[2],r'^stream started \(live repair on, \d+ ms\)$')
        self.assertRegex(lines[3],r'^stream ended by the computer after \d+ s$')
        self.assertEqual(lines[4:],['stopped',f'started {version} on firmware 13.60','trust code: a computer was trusted'])
        self.assertEqual((Path(self.temp.name)/'helper.log').stat().st_mode & 0o777,0o600)
        # Neither the trust codes nor the tokens they unlock are in it.
        text=(Path(self.temp.name)/'helper.log').read_text()
        self.assertNotIn(self.code,re.sub(r'\[\d+\]','',text))
        self.assertNotIn(auth['Authorization'].split()[1],text)

    def test_log_says_why_a_stream_ended_or_could_not_start(self):
        auth=self.unlock();lease=self.session_review(auth)
        self.request('POST','/v1/session',lease)
        self.assertRegex(self.wait_log('stream ended after'),r'^stream ended after \d+ s: the computer stopped answering$')
        lease=self.session_review(auth)
        self.request('POST','/v1/session',lease)
        (Path(self.temp.name)/'logout-user').touch()
        self.wait_log('its user logged out or turned Remote Play off')
        self.assertEqual(self.request('POST','/v1/session',lease)[1]['code'],'session_expired')
        self.wait_log('stream refused: its review ran out or the PS5 user changed')
        (Path(self.temp.name)/'logout-user').unlink()
        auth=self.restart(SF_TEST_LIVE_FAIL='1');lease=self.session_review(auth)
        self.assertEqual(self.request('POST','/v1/session',lease)[1]['code'],'live_failed')
        self.assertRegex(self.wait_log('stream could not start'),r'^stream could not start \(step 9, code -5, \d+ ms\)$')
        lease=self.session_review(auth)
        self.assertEqual(self.request('POST','/v1/pair',lease)[1]['code'],'live_failed')
        self.assertEqual(self.wait_log('pairing could not start'),'pairing could not start (step 9, code -5)')

    def test_log_marks_settings_left_unrestored_and_live_repair_not_used(self):
        auth=self.restart(SF_TEST_LIVE_RESTORE_FAIL='1');lease=self.session_review(auth)
        self.request('POST','/v1/session',lease)
        self.assertEqual(self.request('POST','/v1/session/end',lease)[1]['code'],'live_recovery')
        self.assertRegex(self.wait_log('stream ended by the computer'),r'^stream ended by the computer after \d+ s \(settings not restored\)$')
        self.assertEqual(self.request('GET','/v1/session',auth)[1]['code'],'live_recovery')
        self.wait_log('stream refused: settings from the last stream were not restored')
        auth=self.restart(SF_TEST_LIVE_UNSUPPORTED='1',SF_TEST_FIRMWARE='12.40');lease=self.session_review(auth)
        self.assertIn('stopped (settings not restored)',self.log_lines())
        self.assertIn('started '+(ROOT.parent/'VERSION').read_text().strip()+' on firmware 12.40',self.log_lines())
        self.request('POST','/v1/session',lease)
        # Why the repair was left out: the step it stopped at and the PS5's own code for it.
        self.assertRegex(self.wait_log('stream started'),r'^stream started \(live repair not used: step 9, code -\d+, \d+ ms\)$')
        self.assertEqual(self.request('POST','/v1/session/end',lease)[0],200)
        lease=self.session_review(auth)
        self.assertEqual(self.request('POST','/v1/pair',lease)[0],202)
        self.assertRegex(self.wait_log('pairing started'),r'^pairing started \(live repair not used: step 9, code -\d+\)$')

    def test_log_records_pairing_account_setup_and_wrong_codes(self):
        auth=self.unlock()
        self.assertEqual(self.start_pair(auth)[0],202)
        self.assertEqual(self.request('POST','/v1/cancel',auth)[0],202)
        self.wait_pair_terminal(auth)
        self.wait_log('pairing started (live repair on)')
        self.assertRegex(self.wait_log('pairing cancelled'),r'^pairing cancelled \(code -?\d+\)$')
        self.assertEqual(self.apply(auth)[0],200)
        self.wait_log('account setup: settings saved')
        self.assertEqual(self.request('POST','/v1/prepare',{**auth,'X-Orbit-Play-Review':'0'*64})[1]['code'],'review_required')
        self.wait_log('account setup: setup save failed (review_required, key 0, step 0, code 0)')
        self.assertEqual(self.apply(auth,'restore')[0],200)
        self.wait_log('account setup: settings restored')
        wrong='000000' if self.code!='000000' else '111111'
        for _ in range(8):self.request('POST','/v1/unlock',{'X-Orbit-Play-Code':wrong})
        lines=self.log_lines()
        # One unlock above, five refusals, then one line for the rest of the minute.
        self.assertEqual(lines.count('trust code: a wrong code was refused'),4)
        self.assertEqual(lines.count('trust code: too many wrong tries, none accepted for a minute'),1)

    def test_log_keeps_one_older_file_and_stays_small(self):
        root=Path(self.temp.name)
        old='[1] kept from the file before\n'
        (root/'helper.log').write_text(old+'[2] filler line\n'*2200)
        self.assertGreater((root/'helper.log').stat().st_size,32768)
        auth=self.unlock()
        self.assertTrue((root/'helper.log.1').read_text().startswith(old))
        self.assertEqual(self.log_lines()[-1],'trust code: a computer was trusted')
        self.assertLess((root/'helper.log').stat().st_size,200)
        # The next full file replaces the older one: two files, never more.
        (root/'helper.log').write_text('[3] second filler\n'*2200)
        self.unlock()
        self.assertNotIn('kept from the file before',(root/'helper.log.1').read_text())
        self.assertEqual(sorted(p.name for p in root.glob('helper.log*')),['helper.log','helper.log.1'])
        self.assertEqual(self.request('GET','/v1/status',auth)[0],200)

    def test_log_is_never_written_through_a_link(self):
        root=Path(self.temp.name);target=root/'elsewhere'
        target.write_text('untouched\n')
        (root/'helper.log').unlink();(root/'helper.log').symlink_to(target)
        self.unlock()
        self.assertEqual(target.read_text(),'untouched\n')

    def test_a_trusted_computer_reads_the_log(self):
        self.assertEqual(self.request('GET','/v1/log'),(401,{'code':'locked'}))
        self.assertEqual(self.request('GET','/v1/log',{'Authorization':'Bearer '+'0'*64}),(401,{'code':'locked'}))
        root=Path(self.temp.name)
        (root/'helper.log.1').write_text('[5] from the file before\n')
        with (root/'helper.log').open('a') as log:log.write('[6] quote " slash \\ tab \t and \x01 are dropped\n')
        auth=self.unlock()
        status,data=self.request('GET','/v1/log',auth)
        self.assertEqual((status,list(data)),(200,['log']))
        lines=data['log'].splitlines()
        self.assertEqual(lines[0],'[5] from the file before')
        self.assertIn('[6] quote  slash  tab  and  are dropped',lines)
        self.assertTrue(lines[-1].endswith('trust code: a computer was trusted'))
        self.assertEqual(self.request('POST','/v1/log',auth)[0],404)

    def link_call(self):
        lines=(Path(self.temp.name)/'link-call').read_text().splitlines()
        return lines[0],dict(line.split('=',1) for line in lines[1:])

    def test_link_routes_require_trust(self):
        for method,path in (('GET','/v1/link'),('POST','/v1/link/setup'),('POST','/v1/link/invite'),('POST','/v1/link/leave')):
            self.assertEqual(self.request(method,path)[0],401)
        self.assertFalse((Path(self.temp.name)/'link-started').exists())

    def test_link_setup_on_the_public_server_then_invite_and_leave(self):
        auth=self.unlock()
        self.assertEqual(self.request('GET','/v1/link',auth),(200,{'configured':False,'kind':'ps5','public_server':'https://link.example.test','version':'test'}))
        self.assertEqual(self.request('POST','/v1/link/invite',auth),(409,{'error':'Orbit Link is not set up yet.','ok':False}))
        self.assertEqual(self.request('POST','/v1/link/setup',auth)[0],200)
        self.assertEqual(self.link_call(),('setup',{'server_choice':'public','mode':'create','create':'Home'}))
        status=self.request('GET','/v1/link',auth)[1]
        self.assertTrue(status['configured']);self.assertEqual(status['device']['network'],'Home')
        self.assertEqual(self.request('POST','/v1/link/setup',auth)[0],409)
        self.assertEqual(self.request('POST','/v1/link/invite',auth)[1]['code'],'ABCD-EFGH')
        self.assertEqual(self.request('POST','/v1/link/leave',auth),(200,{'message':'Done.','ok':True}))
        self.assertFalse(self.request('GET','/v1/link',auth)[1]['configured'])

    def test_link_setup_passes_own_server_name_and_code(self):
        auth=self.unlock()
        headers={**auth,'X-Orbit-Play-Link-Server':'https://link.example.org','X-Orbit-Play-Link-Network':'Flat'}
        self.assertEqual(self.request('POST','/v1/link/setup',headers)[0],200)
        self.assertEqual(self.link_call(),('setup',{'server':'https://link.example.org','mode':'create','create':'Flat'}))
        self.request('POST','/v1/link/leave',auth)
        self.assertEqual(self.request('POST','/v1/link/setup',{**auth,'X-Orbit-Play-Link-Code':'abcd-efgh'})[0],200)
        self.assertEqual(self.link_call(),('setup',{'server_choice':'public','mode':'join','code':'abcd-efgh'}))

    def test_link_rejects_unknown_actions_methods_and_long_fields(self):
        auth=self.unlock()
        self.assertEqual(self.request('POST','/v1/link/stop',auth)[0],404)
        self.assertEqual(self.request('POST','/v1/link/status',auth)[0],404)
        self.assertEqual(self.request('GET','/v1/link/setup',auth)[0],405)
        self.assertEqual(self.request('POST','/v1/link/setup',{**auth,'X-Orbit-Play-Link-Server':'x'*200})[0],400)
        self.assertFalse((Path(self.temp.name)/'link-call').exists())

    def test_link_starts_at_launch_only_when_set_up(self):
        root=Path(self.temp.name)
        self.request('GET','/v1/health')
        self.assertFalse((root/'link-started').exists())
        (root/'link').mkdir();(root/'link'/'orbit-link.json').write_text('{}')
        self.restart()
        for _ in range(100):
            if (root/'link-started').exists():break
            time.sleep(0.01)
        self.assertTrue((root/'link-started').exists())

    def test_link_unavailable_is_reported(self):
        auth=self.restart(SF_TEST_LINK_FAIL='1')
        self.assertEqual(self.request('GET','/v1/link',auth),(503,{'code':'link_unavailable'}))

    def test_tunnelled_loopback_connections_never_get_the_trust_code(self):
        self.restart(SF_TEST_LINK_TUNNEL='1')
        c=http.client.HTTPConnection("127.0.0.1",PORT,timeout=5)
        c.request("GET","/")
        r=c.getresponse();body=r.read().decode();c.close()
        self.assertEqual(r.status,403)
        self.assertNotIn(self.code,body)
        self.assertEqual(self.request('GET','/v1/health')[0],200)

    def away_key(self, auth):
        status,data=self.request('POST','/v1/link/key',auth)
        self.assertEqual(status,200)
        self.assertRegex(data['key'],'^[0-9a-f]{64}$')
        return {'Authorization':'Bearer '+data['key']}

    def test_away_key_opens_the_helper_only_through_orbit_link_and_survives_restarts(self):
        away=self.away_key(self.unlock())
        self.assertEqual(self.request('GET','/v1/status',away)[0],401)
        self.restart()
        self.assertEqual(self.request('GET','/v1/status',away)[0],401)
        self.restart(SF_TEST_LINK_TUNNEL='1')
        self.assertEqual(self.request('GET','/v1/status',away)[0],200)
        self.assertEqual(self.request('GET','/v1/link',away)[0],200)
        self.assertEqual(self.request('GET','/v1/status',{'Authorization':'Bearer '+'0'*64})[0],401)
        self.assertEqual(oct((Path(self.temp.name)/'link'/'away-keys').stat().st_mode & 0o777),'0o600')

    def test_away_keys_need_the_trust_code_not_another_away_key(self):
        # Through Orbit Link, a computer trusted with the trust code gets a key...
        auth=self.restart(SF_TEST_LINK_TUNNEL='1')
        away=self.away_key(auth)
        # ...but a key alone can't mint more.
        self.assertEqual(self.request('POST','/v1/link/key',away),(403,{'code':'link_home'}))
        self.assertEqual(self.request('GET','/v1/link/key',auth)[0],405)

    def page_request(self, method, path, headers=None):
        c=http.client.HTTPConnection("127.0.0.1",PORT,timeout=10)
        c.request(method,path,headers={'Host':f'127.0.0.1:{PORT}',**(headers or {})})
        r=c.getresponse();status=r.status;body=r.read().decode();c.close()
        return status,body

    # The pages and notifications in the PS5's language (catalogues in ../i18n).

    def catalogue(self, code):
        path=ROOT.parent/'i18n'/f'{code}.json'
        if not path.is_file():self.skipTest(f'no {code} catalogue')
        return json.loads(path.read_text(encoding='utf-8'))

    def test_pages_are_english_unless_the_browser_asks_for_a_language_there_is(self):
        for language in (None,'en-US','xx','tlh-Latn',''):
            status,body=self.page_request('GET','/',{'Accept-Language':language} if language is not None else None)
            self.assertEqual(status,200)
            self.assertIn('<html lang="en">',body)
            self.assertIn('>Trust your computer</h1>',body)
            self.assertIn('>Console address</p>',body)
        # Marks for the catalogue tool never reach the browser.
        for path in ('/','/away','/computers'):
            self.assertNotIn('data-i18n',self.page_request('GET',path)[1])

    def test_pages_follow_the_browsers_language(self):
        german=self.catalogue('de')
        for path,title in (('/','Trust your computer'),('/away','Play away from home'),('/computers','Trusted computers')):
            status,body=self.page_request('GET',path,{'Accept-Language':'de-AT,de;q=0.9,en;q=0.5'})
            self.assertEqual(status,200)
            self.assertIn('<html lang="de">',body)
            self.assertIn(f'>{german[title]}</h1>',body)
            self.assertNotIn('data-i18n',body)
        # What the helper writes into a page is in that language too, with its numbers and buttons.
        body=self.page_request('GET','/',{'Accept-Language':'de'})[1]
        self.assertIn(f">{german['Console address']}</p>",body)
        self.assertIn(self.code,body)
        body=self.page_request('GET','/away',{'Accept-Language':'de'})[1]
        self.assertIn(f">{german['Get a code']}</button>",body)
        self.unlock()
        key=self.request('POST','/v1/trust/key',self.unlock())[1]['key']
        self.assertEqual(len(key),64)
        body=self.page_request('GET','/computers',{'Accept-Language':'de'})[1]
        self.assertIn(f"{german['At home']}: 1<br>{german['Away from home']}: 0",body)
        self.assertIn(f">{german['Forget computers']}</button>",body)
        status,body=self.page_request('POST','/forget-computers',{'Accept-Language':'de','Content-Length':'0'})
        self.assertIn(german['Every computer was forgotten. Each one needs the new trust code.'],body)

    def test_the_closest_catalogue_is_served(self):
        present={path.stem for path in (ROOT.parent/'i18n').glob('*.json')}
        for tag,code in (('pt','pt-BR'),('pt-PT','pt-PT'),('pt_AO','pt-PT'),('zh-TW','zh-Hant'),('zh-Hant-HK','zh-Hant'),
                         ('zh-CN','zh-Hans'),('zh','zh-Hans'),('nn-NO','nb'),('no','nb'),('JA-jp','ja'),('ar','ar'),('fr;q=1','fr')):
            if code not in present:continue
            body=self.page_request('GET','/',{'Accept-Language':tag})[1]
            direction=' dir="rtl"' if code=='ar' else ''
            self.assertIn(f'<html lang="{code}"{direction}>',body,tag)

    def test_notifications_follow_the_ps5s_language(self):
        german=self.catalogue('de')
        self.process.terminate();self.process.wait(timeout=3);self.process.stdout.close()
        self.launch(SF_TEST_LANGUAGE='de')
        self.assertIn(german['Trust this computer with code {code}'].replace('{code}',self.code),self.notification)
        self.assertIn(german['Open Orbit Play on your computer to connect.'],self.notification)
        # The helper's own answers to the app never change with the language.
        self.assertEqual(self.request('GET','/v1/health')[1]['app'],'orbit-play')

    def test_console_page_offers_an_away_code(self):
        status,body=self.page_request('GET','/')
        self.assertEqual(status,200)
        self.assertIn('href="/away"',body)
        status,body=self.page_request('GET','/away')
        self.assertEqual(status,200)
        self.assertIn("action='/away-code'",body)
        self.assertIn('Get a code',body)
        self.assertIn('Console setup →<br>Not at home? Set up from anywhere',body,'the app\'s own label')
        self.assertIn(self.code,body,'the trust code is on the same screen')
        self.assertNotIn('ABCD-EFGH',body)

    def test_console_page_button_turns_on_orbit_link_and_shows_a_code(self):
        status,body=self.page_request('POST','/away-code',{'Origin':f'http://127.0.0.1:{PORT}','Content-Length':'0'})
        self.assertEqual(status,200)
        self.assertIn('ABCD-EFGH',body)
        self.assertIn('Works once, for 10 minutes',body)
        self.assertIn(self.code,body, 'the trust code stays beside it')
        self.assertEqual(self.link_call()[0],'invite')
        auth=self.unlock()
        self.assertTrue(self.request('GET','/v1/link',auth)[1]['configured'],'Orbit Link was set up on the public server')

    def test_getting_a_code_keeps_the_helper_answering(self):
        self.restart(SF_TEST_LINK_SLOW='3')
        result={}
        worker=threading.Thread(target=lambda:result.update(page=self.page_request('POST','/away-code',{'Content-Length':'0'})))
        worker.start()
        time.sleep(.3)
        started=time.monotonic()
        self.assertEqual(self.request('GET','/v1/health')[0],200)
        self.assertLess(time.monotonic()-started,1,'the helper answers while the server is slow')
        worker.join(15)
        status,body=result['page']
        self.assertEqual(status,200)
        self.assertIn('ABCD-EFGH',body)

    def test_away_code_only_from_this_consoles_page(self):
        self.assertEqual(self.page_request('POST','/away-code',{'Origin':'http://attacker.example','Content-Length':'0'})[0],403)
        self.assertEqual(self.page_request('POST','/away-code',{'Host':'attacker.example','Content-Length':'0'})[0],403)
        self.restart(SF_TEST_LINK_TUNNEL='1')
        status,body=self.page_request('POST','/away-code',{'Content-Length':'0'})
        self.assertEqual(status,403)
        self.assertNotIn('ABCD-EFGH',body)
        self.assertFalse((Path(self.temp.name)/'link-call').exists())

    def test_leaving_the_network_ends_every_away_key(self):
        auth=self.unlock()
        away=self.away_key(auth)
        self.assertEqual(self.request('POST','/v1/link/setup',auth)[0],200)
        self.assertEqual(self.request('POST','/v1/link/leave',auth)[0],200)
        self.restart(SF_TEST_LINK_TUNNEL='1')
        self.assertEqual(self.request('GET','/v1/status',away)[0],401)

    def test_only_the_newest_away_keys_are_kept(self):
        auth=self.unlock()
        keys=[self.away_key(auth) for _ in range(9)]
        self.restart(SF_TEST_LINK_TUNNEL='1')
        self.assertEqual(self.request('GET','/v1/status',keys[0])[0],401)
        for key in keys[1:]:
            self.assertEqual(self.request('GET','/v1/status',key)[0],200)

    def home_key(self, auth):
        status,data=self.request('POST','/v1/trust/key',auth)
        self.assertEqual(status,200)
        self.assertRegex(data['key'],'^[0-9a-f]{64}$')
        return {'Authorization':'Bearer '+data['key']}

    def test_a_trusted_computer_stays_trusted_after_the_helper_restarts(self):
        self.assertEqual(self.request('POST','/v1/trust/key'),(401,{'code':'locked'}))
        auth=self.unlock();home=self.home_key(auth)
        self.assertEqual(self.request('GET','/v1/status',home)[0],200)
        self.restart()
        self.assertEqual(self.request('GET','/v1/status',auth)[0],401,'the trust code\'s token ended with its helper')
        self.assertEqual(self.request('GET','/v1/status',{'Authorization':'Bearer '+'0'*64})[0],401)
        # The saved key does everything a computer trusted with the code does.
        self.assertEqual(self.request('GET','/v1/status',home)[0],200)
        self.assertEqual(self.request('GET','/v1/log',home)[0],200)
        lease=self.session_review(home)
        self.assertEqual(self.request('POST','/v1/session',lease)[0],200)
        self.assertEqual(self.request('POST','/v1/session/end',lease)[0],200)
        self.away_key(home)
        self.assertEqual(oct((Path(self.temp.name)/'home-keys').stat().st_mode & 0o777),'0o600')
        self.assertEqual(self.request('POST','/v1/quit',home),(202,{'state':'stopping'}))
        self.assertEqual(self.process.wait(timeout=3),0)

    def test_home_keys_never_open_the_helper_through_orbit_link(self):
        home=self.home_key(self.unlock())
        self.restart(SF_TEST_LINK_TUNNEL='1')
        self.assertEqual(self.request('GET','/v1/status',home),(401,{'code':'locked'}))

    def test_home_keys_need_the_trust_code_not_a_saved_key(self):
        auth=self.unlock();home=self.home_key(auth);away=self.away_key(auth)
        self.assertEqual(self.request('POST','/v1/trust/key',home),(403,{'code':'trust_code'}))
        self.assertEqual(self.request('GET','/v1/trust/key',auth)[0],404)
        auth=self.restart(SF_TEST_LINK_TUNNEL='1')
        self.assertEqual(self.request('POST','/v1/trust/key',away),(403,{'code':'trust_code'}))
        self.assertEqual(self.request('POST','/v1/trust/forget',away),(403,{'code':'link_home'}))
        # The trust code entered through Orbit Link also saves a key, for when that computer is home.
        later=self.home_key(auth)
        del self.env['SF_TEST_LINK_TUNNEL'];self.restart()
        self.assertEqual(self.request('GET','/v1/status',later)[0],200)
        self.assertEqual(self.request('GET','/v1/status',home)[0],200)

    def test_only_the_newest_home_keys_are_kept(self):
        auth=self.unlock()
        keys=[self.home_key(auth) for _ in range(9)]
        self.restart()
        self.assertEqual(self.request('GET','/v1/status',keys[0])[0],401)
        for key in keys[1:]:
            self.assertEqual(self.request('GET','/v1/status',key)[0],200)

    def test_a_key_that_cannot_be_saved_is_not_handed_out(self):
        (Path(self.temp.name)/'home-keys.new').mkdir()
        auth=self.unlock()
        self.assertEqual(self.request('POST','/v1/trust/key',auth),(500,{'code':'trust_key'}))
        self.assertFalse((Path(self.temp.name)/'home-keys').exists())
        self.assertEqual(self.request('GET','/v1/status',auth)[0],200,'the trust code still works')

    def test_a_computer_forgets_only_its_own_key(self):
        auth=self.unlock();first=self.home_key(auth);second=self.home_key(auth)
        self.assertEqual(self.request('POST','/v1/trust/forget'),(401,{'code':'locked'}))
        self.assertEqual(self.request('POST','/v1/trust/forget',first),(200,{'state':'forgotten'}))
        self.assertEqual(self.request('GET','/v1/status',first)[0],401)
        self.assertEqual(self.request('GET','/v1/status',second)[0],200)
        self.assertEqual(self.request('POST','/v1/trust/forget',auth),(200,{'state':'forgotten'}),'the trust code alone has no key to remove')
        self.restart()
        self.assertEqual(self.request('GET','/v1/status',first)[0],401)
        self.assertEqual(self.request('GET','/v1/status',second)[0],200)

    def test_console_page_counts_and_forgets_trusted_computers(self):
        self.assertIn('href="/computers"',self.page_request('GET','/')[1])
        status,body=self.page_request('GET','/computers')
        self.assertEqual(status,200)
        self.assertIn('No computer is saved on this PS5',body)
        self.assertNotIn('forget-computers',body)
        auth=self.unlock();home=self.home_key(auth);self.home_key(auth);away=self.away_key(auth)
        status,body=self.page_request('GET','/computers')
        self.assertIn('At home: 2<br>Away from home: 1',body)
        self.assertIn("action='/forget-computers'",body)
        for secret in (home,away,auth):self.assertNotIn(secret['Authorization'][7:],body)
        self.assertNotIn(self.code,body)
        old=self.code
        status,body=self.page_request('POST','/forget-computers',{'Origin':f'http://127.0.0.1:{PORT}','Content-Length':'0'})
        self.assertEqual(status,200)
        self.assertIn('Every computer was forgotten',body)
        self.assertNotIn('forget-computers',body)
        # Nothing handed out before opens the helper: saved keys, this run's token, the old code.
        for headers in (home,auth):
            self.assertEqual(self.request('GET','/v1/status',headers),(401,{'code':'locked'}))
        root=Path(self.temp.name)
        self.assertFalse((root/'home-keys').exists())
        self.assertFalse((root/'link'/'away-keys').exists())
        self.assertEqual((root/'trust-code.txt').stat().st_mode & 0o777,0o600)
        self.code=(root/'trust-code.txt').read_text().strip()
        self.assertRegex(self.code,r'^\d{6}$')
        if self.code!=old:
            self.assertEqual(self.request('POST','/v1/unlock',{'X-Orbit-Play-Code':old}),(403,{'code':'code'}))
        self.assertIn(self.code,self.console_page())
        self.assertEqual(self.request('GET','/v1/status',self.unlock())[0],200)
        self.assertIn('No computer is saved on this PS5',self.page_request('GET','/computers')[1])
        self.restart(SF_TEST_LINK_TUNNEL='1')
        self.assertEqual(self.request('GET','/v1/status',away)[0],401)

    def test_forgetting_computers_only_from_this_consoles_page(self):
        home=self.home_key(self.unlock())
        self.assertEqual(self.page_request('POST','/forget-computers',{'Origin':'http://attacker.example','Content-Length':'0'})[0],403)
        self.assertEqual(self.page_request('POST','/forget-computers',{'Host':'attacker.example','Content-Length':'0'})[0],403)
        self.assertEqual(self.page_request('GET','/forget-computers')[0],403)
        self.assertEqual(self.page_request('GET','/computers',{'Host':'attacker.example'})[0],403)
        self.assertEqual(self.request('GET','/v1/status',home)[0],200)
        self.restart(SF_TEST_LINK_TUNNEL='1')
        self.assertEqual(self.page_request('POST','/forget-computers',{'Content-Length':'0'})[0],403)
        self.assertEqual(self.page_request('GET','/computers')[0],403)
        del self.env['SF_TEST_LINK_TUNNEL'];self.restart()
        self.assertEqual(self.request('GET','/v1/status',home)[0],200)

    def test_forgetting_computers_stops_a_stream_in_progress(self):
        home=self.home_key(self.unlock());lease=self.session_review(home)
        self.assertEqual(self.request('POST','/v1/session',lease)[0],200)
        self.assertEqual(self.page_request('POST','/forget-computers',{'Content-Length':'0'})[0],200)
        self.assertEqual(self.request('POST','/v1/session',lease),(401,{'code':'locked'}))
        self.assertEqual(self.request('POST','/v1/session/end',lease),(401,{'code':'locked'}))
        self.wait_marker('live-restored')
        self.wait_log('stream ended after')

    def test_log_records_saved_and_forgotten_computers_without_keys_or_codes(self):
        auth=self.unlock();home=self.home_key(auth);other=self.home_key(auth)
        self.assertEqual(self.request('POST','/v1/trust/forget',other)[0],200)
        old=self.code
        self.assertEqual(self.page_request('POST','/forget-computers',{'Content-Length':'0'})[0],200)
        lines=self.log_lines()
        self.assertEqual([line for line in lines if line.startswith('trusted computers')],
                         ['trusted computers: a computer was saved']*2+
                         ['trusted computers: a computer asked to be forgotten',
                          'trusted computers: all were forgotten on the PS5, with a new trust code'])
        new=(Path(self.temp.name)/'trust-code.txt').read_text().strip()
        for secret in (auth['Authorization'][7:],home['Authorization'][7:],other['Authorization'][7:],old,new):
            self.assertNotIn(secret,'\n'.join(lines))
