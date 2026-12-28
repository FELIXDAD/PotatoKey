"""PotatoKey signed ZIP feed. Run network operations in an isolated helper process."""
import ast
import base64
import ctypes as C
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import zipfile

BASE = 'https://potatomotion.cn/potatokey/'
PUBLIC_KEY = 'UlNBMQAMAAADAAAAgAEAAAAAAAAAAAAAAQABoBphjduib9CX+euCvvqKFK3tyelgNbqrwd0MQUHpmyqUoVmu5B90NYJ+CuBmEp1RNCVSWC4J9oMfpvj/Ymc8vE2f7+FEx5jx/I1oEkckPzEblVo50Gg+4I6aLXQ0Vr9G00pmXEADvUC9FMLWSaKfde13AQxP3/Uo0b7MJaLMO59TS0V2jPHTayhj0caHRL1XdDJbhfVxLjeWhbViDCZfmmlQ9ijqYwuvNMQRCd83n8a8IRilCDSWhqthsu8wSpmV1uxA4mXhjHGCVoxp3CAtAFpfjDVmU3gjWCVA2kYX1KvtEAc5QLVHUPdg24U37GsEZXHmLlBfacPg7Y+9xIT2cRdG/AM+n4gnxA4U37gWQJhP/L75vlv6boZ7dX1FiMxvWoTvn4GVVnOlLGRvGGQ1neeUn2wGWSGEwB6SokhtYOIEauV4YXrQYYdM+XT/R3wOgy4nXj9sh711Q6zVxL7MN4GtpIYhcLle/5ps5AYyNF2HxqRWxRMxCq1uhBDTu+O7'
LIMIT = 16 * 1024 * 1024


def verify(data, signature):
    # RSA-SHA256, PKCS#1 v1.5 via the Windows CNG provider.
    api = C.WinDLL('bcrypt.dll')
    alg, key = C.c_void_p(), C.c_void_p()
    blob = base64.b64decode(PUBLIC_KEY, validate=True)
    digest = hashlib.sha256(data).digest()
    def check(status):
        if status:
            raise ValueError('Invalid release signature')
    check(api.BCryptOpenAlgorithmProvider(C.byref(alg), 'RSA', None, 0))
    try:
        check(api.BCryptImportKeyPair(alg, None, 'RSAPUBLICBLOB', C.byref(key), blob, len(blob), 0))
        padding = C.c_wchar_p('SHA256')
        check(api.BCryptVerifySignature(key, C.byref(padding), digest, len(digest), signature, len(signature), 2))
    finally:
        if key.value:
            api.BCryptDestroyKey(key)
        api.BCryptCloseAlgorithmProvider(alg, 0)


def manifest(raw):
    box = json.loads(raw)
    verify(box['data'].encode('utf8'), base64.b64decode(box['signature'], validate=True))
    meta = json.loads(box['data'])
    v = meta['version']
    if (meta['product'] != 'PotatoKey' or not re.fullmatch(r'\d{1,5}\.\d{1,5}\.\d{1,5}', v)
            or meta['file'] != 'PotatoKey-'+v+'.zip' or not 0 < meta['size'] <= LIMIT
            or not re.fullmatch('[0-9a-f]{64}', meta['sha256'])):
        raise ValueError('Invalid release')
    return meta


def version(meta):
    return tuple(map(int, meta['version'].split('.')))


def validate(meta, data):
    if len(data) != meta['size'] or hashlib.sha256(data).hexdigest() != meta['sha256']:
        raise ValueError('Invalid package')


def unpack(meta, data, stage):
    validate(meta, data)
    names = set()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if sum(entry.file_size for entry in z.infolist()) > 4*LIMIT:
            raise ValueError('Expanded size')
        for item in z.infolist():
            if not re.fullmatch(r'potato_motion/[A-Za-z_][A-Za-z_0-9]*\.py', item.filename):
                raise ValueError('Unexpected file')
            name = item.filename.split('/')[1]
            if name.lower() in names:
                raise ValueError('Duplicate file')
            names.add(name.lower())
            body = z.read(item)
            compile(body, name, 'exec')
            (stage / name).write_bytes(body)
    if not {'__init__.py','distribution.py','updates.py'} <= names:
        raise ValueError('Incomplete add-on')
    info = ast.literal_eval(ast.parse((stage/'__init__.py').read_bytes()).body[0].value)
    if info['name'] != 'PotatoKey' or tuple(info['version']) != version(meta):
        raise ValueError('Wrong version')
    return info


def fetch(file, limit):
    import urllib.request
    class FixedHost(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None
    # Cloudflare answers 403 to urllib's default User-Agent.
    request = urllib.request.Request(BASE+file, headers={'User-Agent':'PotatoKey'})
    with urllib.request.build_opener(FixedHost()).open(request, timeout=12) as stream:
        data = stream.read(limit+1)
        if len(data)>limit or stream.status!=200:
            raise ValueError('Invalid download')
        return data


def worker(folder, apply):
    index = folder/'latest.json'
    if not apply:
        raw = fetch('latest.json', 65536)
        manifest(raw)
        index.write_bytes(raw)
    else:
        meta = manifest(index.read_bytes())
        data = fetch(meta['file'], meta['size'])
        validate(meta, data)
        (folder/'release.zip').write_bytes(data)


if __name__ == '__main__':
    worker(Path(sys.argv[1]), sys.argv[2]=='apply')
