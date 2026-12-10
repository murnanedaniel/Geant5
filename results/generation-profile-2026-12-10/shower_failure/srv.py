import http.server,time,sys,os
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(s):
        p=sys.argv[1]+'/'+os.path.basename(s.path); d=open(p,'rb').read(); s.send_response(200); s.send_header('Content-Length',str(len(d))); s.end_headers()
        n=len(d); t=float(sys.argv[2]); k=64
        for i in range(k): s.wfile.write(d[i*n//k:(i+1)*n//k]); time.sleep(t/k)
    def log_message(s,*a): pass
http.server.ThreadingHTTPServer(('127.0.0.1',18473),H).serve_forever()
