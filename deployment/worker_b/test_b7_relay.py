import socket
import struct
import threading
import unittest
import zlib

from b7_relay import exact, http_request, packet


class LosslessRelay(unittest.TestCase):
    def test_payload_roundtrip_and_partial_http_boundary(self):
        left,right=socket.socketpair()
        raw=bytes(range(256))*1024
        writer=threading.Thread(target=lambda:packet(left,raw))
        writer.start()
        self.assertEqual(packet(right),raw)
        writer.join()
        left.close()
        right.close()
        left,right=socket.socketpair()
        raw=b'POST /call HTTP/1.1\r\nContent-Length: 4\r\n\r\n1234'
        def send():
            left.sendall(raw[:37])
            left.sendall(raw[37:])
        writer=threading.Thread(target=send)
        writer.start()
        self.assertEqual(http_request(right),raw)
        writer.join()
        left.close()
        right.close()

    def test_corrupt_or_truncated_packet_is_rejected(self):
        for raw in [b'bad',zlib.compress(b'ok')+b'extra']:
            left,right=socket.socketpair()
            left.sendall(struct.pack('!I',len(raw))+raw)
            with self.assertRaises((ValueError,zlib.error)):
                packet(right)
            left.close()
            right.close()
        left,right=socket.socketpair()
        left.sendall(b'12')
        left.close()
        with self.assertRaises(EOFError):
            exact(right,4)
        right.close()


if __name__=='__main__':
    unittest.main()
