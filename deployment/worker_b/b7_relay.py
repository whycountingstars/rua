import argparse
import hashlib
import json
import socket
import socketserver
import struct
import sys
import time
import zlib
from pathlib import Path

LIMIT = 8*1024**2


def exact(stream, length):
    result=bytearray()
    while len(result)<length:
        chunk=stream.recv(length-len(result))
        if not chunk:
            raise EOFError('Truncated relay packet')
        result.extend(chunk)
    return bytes(result)


def packet(stream, raw=None):
    if raw is not None:
        compressed=zlib.compress(raw,3)
        if len(raw)>LIMIT or len(compressed)>LIMIT:
            raise ValueError('Payload too large')
        stream.sendall(struct.pack('!I',len(compressed))+compressed)
        return len(compressed)
    length=struct.unpack('!I',exact(stream,4))[0]
    if length>LIMIT:
        raise ValueError('Packet too large')
    decoder=zlib.decompressobj()
    raw=decoder.decompress(exact(stream,length),LIMIT+1)
    if len(raw)>LIMIT or not decoder.eof or decoder.unused_data:
        raise ValueError('Invalid compressed payload')
    return raw


def http_request(stream):
    content=bytearray()
    while b'\r\n\r\n' not in content:
        chunk=stream.recv(4096)
        if not chunk:
            raise EOFError('Incomplete HTTP headers')
        content.extend(chunk)
        if len(content)>LIMIT:
            raise ValueError('Headers too large')
    end=content.index(b'\r\n\r\n')+4
    headers=content[:end].decode('iso-8859-1').split('\r\n')
    sizes=[int(line.split(':',1)[1]) for line in headers[1:]
           if line.lower().startswith('content-length:')]
    if len(sizes)!=1 or not 0<=sizes[0]<=LIMIT-end:
        raise ValueError('One valid Content-Length required')
    length=end+sizes[0]
    if len(content)>length:
        raise ValueError('Pipelined HTTP unsupported')
    if len(content)<length:
        content.extend(exact(stream,length-len(content)))
    return bytes(content)


def serve_remote(port, target, log):
    class Handler(socketserver.BaseRequestHandler):
        def handle(self):
            self.request.settimeout(150)
            started=time.perf_counter()
            raw=packet(self.request)
            with socket.create_connection(('127.0.0.1',target),timeout=150) as connection:
                connection.sendall(raw)
                response=bytearray()
                while chunk:=connection.recv(65536):
                    response.extend(chunk)
                    if len(response)>LIMIT:
                        raise ValueError('Response too large')
            compressed=packet(self.request,bytes(response))
            if log:
                record=dict(raw_request_bytes=len(raw),response_bytes=len(response),
                            response_compressed_bytes=compressed,
                            request_sha256=hashlib.sha256(raw).hexdigest(),
                            elapsed_s=time.perf_counter()-started)
                with log.open('a') as handle:
                    handle.write(json.dumps(record)+'\n')

    with Server(('127.0.0.1',port),Handler) as server:
        print('B7_REMOTE_RELAY_READY',port,flush=True)
        server.serve_forever(poll_interval=.5)


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address=True
    daemon_threads=True


def serve_local(node_id, port, remote_port, log):
    sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'远程算力'))
    from b2_manage import keepalive
    from remote_207 import node_connection

    with node_connection(node_id) as node:
        keepalive(node)
        transport=node.get_transport()

        class Handler(socketserver.BaseRequestHandler):
            def handle(self):
                self.request.settimeout(150)
                started=time.perf_counter()
                raw=http_request(self.request)
                channel=transport.open_channel('direct-tcpip',('127.0.0.1',remote_port),
                                               self.request.getpeername(),timeout=150)
                try:
                    compressed=packet(channel,raw)
                    response=packet(channel)
                    self.request.sendall(response)
                    if log:
                        record=dict(raw_request_bytes=len(raw),compressed_bytes=compressed,
                                    request_sha256=hashlib.sha256(raw).hexdigest(),
                                    response_bytes=len(response),elapsed_s=time.perf_counter()-started)
                        with log.open('a') as handle:
                            handle.write(json.dumps(record)+'\n')
                finally:
                    channel.close()

        with Server(('127.0.0.1',port),Handler) as server:
            print('B7_LOCAL_RELAY_READY',port,flush=True)
            try:
                server.serve_forever(poll_interval=.5)
            except KeyboardInterrupt:
                pass


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['local','remote'])
    parser.add_argument('--node',default='204')
    parser.add_argument('--port',type=int,default=18929)
    parser.add_argument('--target',type=int,default=18927)
    parser.add_argument('--log',type=Path)
    args=parser.parse_args()
    if args.mode=='remote':
        serve_remote(args.port,args.target,args.log)
    else:
        serve_local(args.node,args.port,args.port,args.log)


if __name__=='__main__':
    main()
