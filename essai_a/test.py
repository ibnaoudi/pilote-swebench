import sys
try:
    from astropy.modeling import models
    from astropy.modeling.separable import separability_matrix
    interne = models.Linear1D(10) & models.Linear1D(5)
    m = separability_matrix(models.Pix2Sky_TAN() & interne)
    bloc = m[2:, 2:].tolist()
except Exception as e:
    print("script cassé :", repr(e))
    sys.exit(2)
print(bloc)
sys.exit(0 if bloc == [[True, False], [False, True]] else 1)
