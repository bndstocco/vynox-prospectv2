import sys, time
sys.path.insert(0, r"C:\Users\Bernardo Stocco\Desktop\Empresa\Prospect V2\vynox-leads")
from search import list_empresas_cnpjs

filters = {"cnae": "2512800", "cnae_codes": ["2512800"], "cnae_secundario": False}
t=time.time()
cnpjs = list_empresas_cnpjs(filters)
print("cnpjs count:", len(cnpjs), "in", round(time.time()-t,3),"s", flush=True)
print("first 3:", cnpjs[:3], flush=True)
