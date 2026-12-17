import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'external/RPent'))
from rpent.robots.components.pi05_vla_client import Pi05VLAClient  # noqa: E402


class Rpc:
    def __init__(self):
        self.calls=[]

    def call(self, method, args=(), **kwargs):
        self.calls.append((method,args,kwargs))
        return np.zeros((1,5,7),dtype=np.float32)


class NativeProtocol(unittest.TestCase):
    def test_real_client_batches_input_strips_chunk_and_preserves_options(self):
        rpc=Rpc()
        client=Pi05VLAClient(rpc,embodiment='libero')
        source=dict(main_images=np.zeros((256,256,3),np.uint8),
                    wrist_images=np.full((256,256,3),30,np.uint8),
                    states=np.arange(8,dtype=np.float32),task_descriptions='pick the can')
        output=client.predict(source,{'mode':'eval'})
        method,args,options=rpc.calls[0]
        self.assertEqual(method,'vla.predict')
        self.assertEqual(args[0]['main_images'].shape,(1,256,256,3))
        self.assertEqual(args[0]['states'].shape,(1,8))
        self.assertEqual(args[0]['task_descriptions'],['pick the can'])
        self.assertEqual(args[1],{'mode':'eval'})
        self.assertEqual(options['timeout_s'],120)
        self.assertEqual(output.shape,(5,7))
        self.assertEqual(source['states'].shape,(8,))


if __name__=='__main__':
    unittest.main()
