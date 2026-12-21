"""Independent SQL controls on what actually reaches the published reports."""
from pathlib import Path
from decimal import Decimal
import csv,json,sqlite3
H=Path(__file__).resolve().parent
db=sqlite3.connect(':memory:')
def read(path):
    with (H/path).open() as f:return list(csv.DictReader(f))
r=read('retail/monthly-bridge.csv'); b=read('bikeshare/hourly-profile.csv')
country=read('retail/country-bridge.csv'); cm=read('retail/monthly-country-bridge.csv'); mo=read('retail/monthly-orders.csv')
checks=json.loads((H/'retail/checks.json').read_text())
db.execute('CREATE TABLE retail(month TEXT PRIMARY KEY,positive_lines INT,credit_lines INT,other_lines INT,positive_mills INT,credit_mills INT,other_mills INT,signed_mills INT)')
def mills(n):
    m=Decimal(n)*1000;assert int(m)==m;return int(m)
db.executemany('INSERT INTO retail VALUES(?,?,?,?,?,?,?,?)',[(v['month'],*[int(v[k+'_lines']) for k in ['positive','credit','other']],*[mills(v[k+'_gbp']) for k in ['positive','credit','other','signed_total']]) for v in r])
cols=['invoice_lines','positive_lines','credit_lines','other_lines','orders']
db.execute('CREATE TABLE country(country TEXT PRIMARY KEY,invoice_lines INT,positive_lines INT,credit_lines INT,other_lines INT,orders INT,positive_mills INT,credit_mills INT,other_mills INT,signed_mills INT)')
db.executemany('INSERT INTO country VALUES(?,?,?,?,?,?,?,?,?,?)',[(v['country'],*[int(v[k]) for k in cols],*[mills(v[k+'_gbp']) for k in ['positive','credit','other','signed_total']]) for v in country])
db.execute('CREATE TABLE month_country(month TEXT,country TEXT,invoice_lines INT,positive_lines INT,credit_lines INT,other_lines INT,orders INT,positive_mills INT,credit_mills INT,other_mills INT,signed_mills INT,PRIMARY KEY(month,country))')
db.executemany('INSERT INTO month_country VALUES(?,?,?,?,?,?,?,?,?,?,?)',[(v['month'],v['country'],*[int(v[k]) for k in cols],*[mills(v[k+'_gbp']) for k in ['positive','credit','other','signed_total']]) for v in cm])
db.execute('CREATE TABLE monthly_orders(month TEXT PRIMARY KEY,orders INT)')
db.executemany('INSERT INTO monthly_orders VALUES(?,?)',[(v['month'],int(v['orders'])) for v in mo])
db.execute('CREATE TABLE bike(year TEXT,day_type TEXT,hour INT,hours INT,casual INT,registered INT,rides INT,PRIMARY KEY(year,day_type,hour))')
db.executemany('INSERT INTO bike VALUES(?,?,?,?,?,?,?)',[(v['year'],v['day_type'],*[int(v[k]) for k in ['hour','hours','casual','registered','rides']]) for v in b])
db.executescript((H/'review.sql').read_text())
assert db.execute('SELECT * FROM reporting_control').fetchone()==(10666684544,-896812490,-22124120,9747747934,0,541909)
assert db.execute('SELECT COUNT(*) FROM retail WHERE positive_mills+credit_mills+other_mills!=signed_mills').fetchone()==(0,)
# New dashboard aggregates: 38 countries, 314 month-country rows, distinct InvoiceNo orders.
assert (checks['orders'],checks['countries'],checks['top_country_by_net_sales'])==(25900,38,'United Kingdom')
assert db.execute('SELECT COUNT(*) FROM month_country').fetchone()==(314,)
assert db.execute('SELECT count(*),sum(invoice_lines),sum(orders) FROM country').fetchone()==(38,541909,25900)
assert db.execute('SELECT sum(orders) FROM monthly_orders').fetchone()==(25900,)
assert db.execute('SELECT country FROM country ORDER BY signed_mills DESC LIMIT 1').fetchone()==('United Kingdom',)
assert db.execute('SELECT COUNT(*) FROM month_country WHERE positive_mills+credit_mills+other_mills!=signed_mills').fetchone()==(0,)
assert db.execute('''SELECT COUNT(*) FROM (
  SELECT month,positive_lines,credit_lines,other_lines,positive_mills,credit_mills,other_mills,signed_mills FROM retail
  EXCEPT SELECT month,SUM(positive_lines),SUM(credit_lines),SUM(other_lines),SUM(positive_mills),SUM(credit_mills),SUM(other_mills),SUM(signed_mills) FROM month_country GROUP BY month)''').fetchone()==(0,)
assert db.execute('''SELECT COUNT(*) FROM (
  SELECT country,invoice_lines,positive_lines,credit_lines,other_lines,orders,positive_mills,credit_mills,other_mills,signed_mills FROM country
  EXCEPT SELECT country,SUM(invoice_lines),SUM(positive_lines),SUM(credit_lines),SUM(other_lines),SUM(orders),SUM(positive_mills),SUM(credit_mills),SUM(other_mills),SUM(signed_mills) FROM month_country GROUP BY country)''').fetchone()==(0,)
assert db.execute('''SELECT COUNT(*) FROM (
  SELECT month,orders FROM monthly_orders
  EXCEPT SELECT month,SUM(orders) FROM month_country GROUP BY month)''').fetchone()==(0,)
assert db.execute('SELECT sum(hours),sum(rides) FROM bike WHERE year=\'All\'').fetchone()==(17379,3292679)
assert db.execute('SELECT count(*) FROM bike WHERE casual+registered != rides').fetchone()==(0,)
peaks=list(db.execute('SELECT year,day_type,hour FROM profile_rank WHERE peak_rank=1'))
assert len(peaks)==6 and all(h==(17 if d=='Working day' else 13) for _,d,h in peaks)
print('Verified retail signed-amount bridge, monthly reconciliation, country and order controls, file counts, rider splits and all six peak rankings.')
