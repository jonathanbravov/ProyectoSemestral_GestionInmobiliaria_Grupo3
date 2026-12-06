import os
import sys

# Permite importar `apps...` al ejecutar pytest desde backend/.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
