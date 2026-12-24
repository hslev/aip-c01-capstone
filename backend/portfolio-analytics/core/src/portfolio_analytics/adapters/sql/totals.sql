-- What the load is checked on: one row per year of loss. Sums stay exact
-- (sum over decimal is decimal(38, s)), and the caller adds the years up.
SELECT
  yearofloss,
  count(*) AS row_count,
  min(asofdate) AS as_of_min,
  max(asofdate) AS as_of_max,
  sum(basefloodelevation) AS sum_basefloodelevation,
  sum(lowestadjacentgrade) AS sum_lowestadjacentgrade,
  sum(lowestfloorelevation) AS sum_lowestfloorelevation,
  sum(amountpaidonbuildingclaim) AS sum_amountpaidonbuildingclaim,
  sum(amountpaidoncontentsclaim) AS sum_amountpaidoncontentsclaim,
  sum(amountpaidonincreasedcostofcomplianceclaim) AS sum_amountpaidonincreasedcostofcomplianceclaim,
  sum(netbuildingpaymentamount) AS sum_netbuildingpaymentamount,
  sum(netcontentspaymentamount) AS sum_netcontentspaymentamount,
  sum(neticcpaymentamount) AS sum_neticcpaymentamount,
  sum(latitude) AS sum_latitude,
  sum(longitude) AS sum_longitude,
  sum(totalsalvagerecovery) AS sum_totalsalvagerecovery,
  sum(totalbldgclaimpmtrecovery) AS sum_totalbldgclaimpmtrecovery,
  sum(totalcontentsclaimpmtrecovery) AS sum_totalcontentsclaimpmtrecovery,
  sum(totaliccclaimpmtrecovery) AS sum_totaliccclaimpmtrecovery,
  sum(totalsubrogationrecovery) AS sum_totalsubrogationrecovery
FROM portfolio.nfip_loss_records
GROUP BY yearofloss
