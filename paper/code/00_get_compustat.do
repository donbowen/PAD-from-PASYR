* 00_get_compustat.do -- Compustat North America annual extract for the report (WRDS).
*
* Run from paper/:  StataMP-64.exe /e do code/00_get_compustat.do
* Writes data/compustat_funda.dta (licensed data; data/ is not in git).
* Needs a WRDS account and the ODBC DSN wrds-pgdata-64.

clear
set more off

local query = ///
  "SELECT lnk.lpermno, cst.gvkey, cst.fyear, cst.datadate, cst.sich, cst.fic, " ///
+ "       cst.at, cst.sale, cst.xrd, cst.oibdp " ///
+ "FROM comp.funda cst " ///
+ "LEFT JOIN crsp.ccmxpf_lnkhist lnk " ///
+ "  ON cst.gvkey = lnk.gvkey AND lnk.linktype IN ('LU','LC') AND lnk.linkprim IN ('P','C') " ///
+ "  AND lnk.linkdt <= cst.datadate AND (cst.datadate <= lnk.linkenddt OR lnk.linkenddt IS NULL) " ///
+ "WHERE cst.indfmt = 'INDL' AND cst.datafmt = 'STD' AND cst.popsrc = 'D' AND cst.consol = 'C' " ///
+ "  AND cst.fyear BETWEEN 1975 AND 2025 " ///
+ "ORDER BY cst.gvkey, cst.datadate"

odbc load, exec("`query'") dsn("wrds-pgdata-64")

duplicates drop gvkey fyear, force
* fill SIC backward and forward within firm
destring gvkey, gen(gvkey_n)
bysort gvkey_n (fyear): replace sich = sich[_n-1] if missing(sich)
gsort gvkey_n -fyear
by gvkey_n: replace sich = sich[_n-1] if missing(sich)
drop gvkey_n
sort gvkey fyear
compress
save "data/compustat_funda.dta", replace
