"""
run_all.py -- rebuild every figure, table and number in the report, then the PDF.

    python paper/code/run_all.py            # all steps
    python paper/code/run_all.py 02 04      # only these steps

Set the input paths first (see common.py). 01 takes about 5 minutes; the rest under 2 each.
Step 03 must run before 04 (it writes data/_sale_patents.parquet).
"""

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
STEPS = ['01_pad_trends.py', '02_validation.py', '03_link.py', '04_public_firms.py']
want = sys.argv[1:]
for s in STEPS:
    if want and s[:2] not in want:
        continue
    print(f'== {s}', flush=True)
    subprocess.run([sys.executable, os.path.join(HERE, s)], cwd=HERE, check=True)
print('== latexmk', flush=True)
subprocess.run(['latexmk', '-pdf', '-interaction=nonstopmode', 'main.tex'],
               cwd=os.path.dirname(HERE), check=True)
