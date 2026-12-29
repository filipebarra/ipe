import numpy as np, math
def fantoma(view="MLO", h=2400, w=1900, a=420, b=1500, prof=1300, cy=None, lado="R", cortar_baixo=False, ruido=6, seed=0):
    """Mama com a parede à esquerda (lado R) ou à direita (L). MLO: triângulo do peitoral (0,0)-(a,0)-(0,b)."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    cy = h * (0.55 if view == "MLO" else 0.5) if cy is None else cy
    sy = h * 0.47 if not cortar_baixo else h * 0.62
    mama = ((x / prof) ** 2 + ((y - cy) / sy) ** 2) < 1.0
    if view == "MLO":
        mama |= (x / (a * 1.3) + y / (b * 1.05)) < 1.0
    img = np.full((h, w), 10.0, np.float32)
    img[mama] = 110 + 25 * np.sin(x[mama] / 37.0) * np.cos(y[mama] / 53.0)   # glândula/gordura
    if view == "MLO":
        pe = (x / a + y / b) < 1.0
        img[pe & mama] = 200
    img += rng.normal(0, ruido, img.shape)
    img = np.clip(img, 0, 255).astype(np.uint8)
    # mamilo verdadeiro
    if view == "MLO":
        n = math.hypot(1 / a, 1 / b)
        ys = np.arange(h); faixa = np.where(mama.any(1), mama.argmin(1), 0).astype(float)
        faixa[mama.all(1)] = w
        d = (faixa / a + ys / b - 1) / n
        yn = int(np.argmax(d)); xn = faixa[yn]
    else:
        yn = int(cy); xn = prof
    if lado == "L":
        img = img[:, ::-1].copy(); xn = w - 1 - xn
    return img, (float(xn), float(yn))
