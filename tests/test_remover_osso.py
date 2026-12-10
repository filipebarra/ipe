"""0.100.183: tirar o osso da angio-TC no 3D — ideia do Inobitec ("Remove Bone Tissue")."""
import numpy as np

from ipe.imaging.render3d import Renderer3D
from ipe.imaging.volume import Volume


def _angio():
    z, y, x = np.mgrid[0:80, 0:100, 0:100].astype(np.float32)
    d = np.full(z.shape, -1000.0, np.float32)
    corpo = (y - 50) ** 2 + (x - 50) ** 2 < 46 ** 2
    d[corpo] = 40
    # "vértebra": cilindro de 26 mm com cortical de 3 mm (950 HU) e trabecular 250 HU
    r = np.sqrt((y - 70) ** 2 + (x - 50) ** 2)
    d[r < 13] = 250
    d[(r >= 10) & (r < 13)] = 950
    # "aorta": tubo de 22 mm a 330 HU, longe da vértebra, com uma placa fina (900 HU, 1 mm)
    ra = np.sqrt((y - 35) ** 2 + (x - 50) ** 2)
    d[ra < 11] = 330
    d[(ra >= 10) & (ra < 11) & (x < 46) & (z > 30) & (z < 36)] = 900
    vol = Volume(data=d, origin=np.zeros(3), row_dir=np.array([1.0, 0, 0]), col_dir=np.array([0, 1.0, 0]),
                 slice_vec=np.array([0, 0, 1.0]), dx=1.0, dy=1.0, window=(600, 200), source_path="x")
    return vol, (r < 13), (ra < 9)


def test_osso_sai_e_aorta_fica():
    vol, vert, aorta = _angio()
    r = Renderer3D(vol, max_dim=100)
    n = r.remove_bone()
    assert n > 0
    vis = r.mask
    assert vis.shape == vol.data.shape
    assert vis[vert].mean() < 0.05, "a vértebra sai quase inteira"
    assert vis[aorta].mean() > 0.95, "a aorta fica"
    r.mask = None                       # "Volume inteiro" desfaz


def test_nao_mexe_fora_da_tc():
    vol, _v, _a = _angio()
    vol.data = vol.data + 2000.0        # parece RM (sem ar a −1000)
    r = Renderer3D(vol, max_dim=100)
    assert r.remove_bone() == 0
