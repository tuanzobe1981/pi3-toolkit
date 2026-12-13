#!/usr/bin/python3
"""Read-only local readiness check for an installed Pi Connect service."""
import http.client
import json
from pathlib import Path
import ssl
import sys

def verify(cert=Path('/etc/pi-connect/server.crt'),port=9443):
    pem=cert.read_text(encoding='ascii')
    reference=ssl.PEM_cert_to_DER_cert(pem)
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    ctx.load_verify_locations(cadata=pem)
    client=http.client.HTTPSConnection('127.0.0.1',port,timeout=6,context=ctx)
    try:
        client.connect()
        if client.sock.getpeercert(binary_form=True)!=reference:
            raise ValueError('Unexpected local certificate')
        tls=client.sock.version()
        client.request('GET','/v1/state',headers={'Connection':'close','Accept':'application/json'})
        r=client.getresponse()
        if r.status!=401 or not 0<int(r.getheader('Content-Length','-1'))<=2048 or r.getheader('Cache-Control')!='no-store':
            raise ValueError('Unexpected access to /v1/state')
        data=json.loads(r.read(2049))
        if not isinstance(data,dict) or set(data)!={'error'} or not isinstance(data['error'],str):
            raise ValueError('Unexpected access response')
        return {'local_tls':tls,'certificate_match':True,'unpaired_http':401,'status':'PASS'}
    finally:client.close()

if __name__=='__main__':
    try:result=verify()
    except Exception as e:
        print(json.dumps({'status':'CHECK_FAILED','type':type(e).__name__}))
        sys.exit(2)
    print(json.dumps(result))
