"""BUG-032/033/034/056 regression tests; synthetic temp fixtures only."""
import ast,json,re,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
SOURCE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(SOURCE));sys.path.insert(0,str(SOURCE/'tests'))
import in_place_packaging as p
import packaging_readiness as pr
from agent_packaging import verify_agent_environment
from thread_diagnostics import ThreadDiagnostics
from test_native_input_pins import image


class Bug032(unittest.TestCase):
    def test_standard_spec_carries_assets_and_modules(self):
        text=(SOURCE/'Offline GPT.spec').read_text(encoding='utf-8')
        tree=ast.parse(text)
        analysis=next(n for n in ast.walk(tree) if isinstance(n,ast.Call) and getattr(n.func,'id','')=='Analysis')
        args={k.arg:k.value for k in analysis.keywords}
        datas=ast.unparse(args['datas']);hidden=ast.unparse(args['hiddenimports'])
        self.assertIn('codex-rejected-cas.pem',datas)
        for name in ['contracts.bridge','imaging.compose','assistant_actions','assistant_agent','assistant_host','pc_control','research_evidence','research_network','intelligence_actions','intelligence_engine','intelligence_host','ui_preferences']:
            self.assertIn(repr(name),hidden);self.assertTrue((SOURCE/(name.replace('.','/')+'.py')).is_file(),name)
        self.assertTrue((SOURCE/'codex-rejected-cas.pem').is_file())


class Bug033(unittest.TestCase):
    def run_reader(self,stdout):
        with patch('subprocess.run',return_value=SimpleNamespace(stdout=stdout)):
            return p._authenticode_signatures(['C:/x.dll'])
    def test_single_object_is_normalized_to_list(self):
        self.assertEqual(self.run_reader('{"Path":"C:/x.dll"}'),[{'Path':'C:/x.dll'}])
        self.assertEqual(self.run_reader('[{"Path":"a"},{"Path":"b"}]'),[{'Path':'a'},{'Path':'b'}])
    def test_powershell_uses_input_object(self):
        with patch('subprocess.run',return_value=SimpleNamespace(stdout='[]')) as run:
            p._authenticode_signatures(['C:/x.dll'])
        self.assertIn('ConvertTo-Json -InputObject @($rows)',run.call_args[0][0][-1])
    def test_external_ui_matching_installed_bytes_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            r=Path(folder);a=r/'Application';(a/'ui').mkdir(parents=True);s=r/'Source';s.mkdir()
            (a/'Offline GPT.exe').write_bytes(b'exe');(a/'ui/index.html').write_bytes(b'same')
            (s/'ui').mkdir();(s/'ui/index.html').write_bytes(b'canonical');(s/'app.py').write_text('pass\n')
            (s/'SOURCE_MANIFEST.sha256').write_text(p.digest(s/'app.py')+'  app.py\n'+p.digest(s/'ui/index.html')+'  ui/index.html\n')
            outside=r/'outside.html';outside.write_bytes(b'same')
            analysis=SimpleNamespace(binaries=[],datas=[('ui/index.html',str(outside),'DATA')],pure=[],scripts=[('app',str(s/'app.py'),'PYSOURCE')])
            with patch('PyInstaller.archive.readers.CArchiveReader'):
                with self.assertRaisesRegex(ValueError,'Noncanonical'):p.validate_analysis(analysis,a,s,r/'receipt.json')


class Bug034(unittest.TestCase):
    def test_extended_paths(self):
        bs=chr(92)
        self.assertEqual(pr._extended_path(bs+bs+'server'+bs+'share'+bs+'f.txt'),bs*2+'?'+bs+'UNC'+bs+'server'+bs+'share'+bs+'f.txt')
        self.assertEqual(pr._extended_path('C:'+bs+'a'+bs+'b'),bs*2+'?'+bs+'C:'+bs+'a'+bs+'b')
        self.assertEqual(pr._extended_path(bs*2+'?'+bs+'C:'+bs+'a'),bs*2+'?'+bs+'C:'+bs+'a')
    @unittest.skipUnless(sys.platform=='win32','Win32 allocation query')
    def test_zero_inode_files_are_all_counted(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for n in 'abc':(root/'cat').mkdir(exist_ok=True);(root/'cat'/n).write_bytes(b'x'*10)
            real=Path.lstat
            def zero(path,*a,**k):
                st=real(path,*a,**k)
                return SimpleNamespace(st_dev=st.st_dev,st_ino=0,st_nlink=1,st_mode=st.st_mode,st_size=st.st_size,st_file_attributes=st.st_file_attributes)
            with patch.object(Path,'lstat',zero):result=pr.storage_inventory(root)
            self.assertEqual(result['categories']['cat']['files'],3)
    def test_sqlite_connections_are_closed(self):
        self.assertIn('contextlib.closing(sqlite3.connect',(SOURCE/'packaging_readiness.py').read_text(encoding='utf-8'))


class Bug056(unittest.TestCase):
    def test_truncated_pe_directory_is_value_error(self):
        data=bytearray(image())
        import struct;struct.pack_into('<I',data,152+108,4)
        with self.assertRaisesRegex(ValueError,'Truncated PE'):p.native_image_digest(bytes(data))
    def test_none_metadata_does_not_crash(self):
        pins={'mcp':('mcp','1.0','a'*64)}
        rows=[SimpleNamespace(metadata=None,version='9'),SimpleNamespace(metadata={'Name':'mcp'},version='1.0')]
        verify_agent_environment(pins,rows)
    def test_close_releases_fatal_handler_when_sampler_fails(self):
        import faulthandler
        with tempfile.TemporaryDirectory() as folder:
            d=ThreadDiagnostics(Path(folder)/'d.log',interval=60)
            was=faulthandler.is_enabled()
            d.start()
            try:
                with patch.object(d.sampler,'__exit__',side_effect=RuntimeError('stuck')):
                    with self.assertRaises(RuntimeError):d.close()
                self.assertFalse(d.owns_fatal)
                self.assertEqual(faulthandler.is_enabled(),was)
            finally:
                d.sampler.__exit__(None,None,None);d.close()
                if faulthandler.is_enabled() and not was:faulthandler.disable()
    def test_destination_keys_are_slash_normalized(self):
        text=(SOURCE/'in_place_packaging.py').read_text(encoding='utf-8')
        self.assertNotRegex(text,r"\['destination'\]\.casefold\(\)")


if __name__=='__main__':unittest.main()
