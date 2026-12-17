import importlib.util
import json

for name in ['matplotlib','contourpy','cycler','fontTools','kiwisolver','pyparsing',
             'dateutil','packaging','PIL','six','networkx','lxml','cv2','h5py','imageio']:
    spec=importlib.util.find_spec(name)
    print(json.dumps(dict(name=name,origin=spec.origin if spec else None)),flush=True)
