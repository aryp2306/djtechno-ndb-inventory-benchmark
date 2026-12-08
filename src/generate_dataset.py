"""Deterministic synthetic inventory dataset. Does NOT imitate actual company records."""
import argparse, csv, hashlib, json, random
from pathlib import Path

def generate(outdir: Path, branches=4, products=100, seed=20261024):
    if branches < 1 or products < 1: raise ValueError('branches and products must be positive')
    outdir.mkdir(parents=True,exist_ok=True)
    rng=random.Random(seed)
    specs=[('branches.csv',['branch_id','branch_name'],
            [(i,f'Branch_{i:02d}') for i in range(1,branches+1)]),
           ('products.csv',['product_id','sku','category'],
            [(i,f'SKU-{i:05d}',f'Category_{1 + (i-1)%5}') for i in range(1,products+1)]),
           ('inventory.csv',['branch_id','product_id','quantity'],
            [(b,p,rng.randint(300,600)) for b in range(1,branches+1) for p in range(1,products+1)])]
    files={}
    for filename,fields,rows in specs:
        path=outdir/filename
        with path.open('w',newline='',encoding='utf-8') as f:
            writer=csv.writer(f);writer.writerow(fields);writer.writerows(rows)
        files[filename]={'rows':len(rows),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
    metadata={'kind':'SYNTHETIC_NOT_REAL_BUSINESS_DATA','seed':seed,'branches':branches,'products':products,'files':files}
    (outdir/'dataset_manifest.json').write_text(json.dumps(metadata,indent=2),encoding='utf-8')
    return metadata

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',default='artifacts/dataset');p.add_argument('--branches',type=int,default=4)
    p.add_argument('--products',type=int,default=100);p.add_argument('--seed',type=int,default=20261024)
    a=p.parse_args();print(json.dumps(generate(Path(a.output),a.branches,a.products,a.seed),indent=2))
