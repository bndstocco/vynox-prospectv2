import search
f={'cnae':'2512800','cnae_desc':'Fabricação de esquadrias de metal','cnae_codes':[],'cnae_secundario':False,'uf':'SC','municipio':'Todos','situacoes':['Ativa'],'portes':['Micro empresa','Empresa de pequeno porte'],'simples':'Sim','mei':'Nao','capital_min':'0','capital_max':'100000','data_abertura_ini':'2026-01-01','data_abertura_fim':'2026-12-30','whatsapp_confirmado':True}
print('whatsapp True:', search.count_empresas(f))
f2=dict(f); f2['whatsapp_confirmado']=False
print('whatsapp False:', search.count_empresas(f2))
