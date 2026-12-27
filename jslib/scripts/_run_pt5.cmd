@echo off
cd /d C:\Users\86137\Desktop\pylightcharts
python -m pytest tests -q --tb=no -p no:cacheprovider -n 2 -rf > _pt5.log 2>&1
