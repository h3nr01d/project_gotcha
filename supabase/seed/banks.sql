-- Bank list for public.banks (DATA-009, DEC-026). Run once after the migrations; safe to run again:
-- existing rows are left as they are.
--
-- Checked 2026-12-28. Every bank is on the CBN's current register (cbn.gov.ng, Supervision ->
-- Financial Institutions: commercial, merchant and non-interest banks). Codes come from:
--   A: the CBN's own NUBAN code table (2010). 076 and 082 are listed there under the predecessor
--      banks, Skye Bank and BankPHB.
--   B: [ASSUMPTION] two third-party lists that agree (Paystack's bank API and one published list, or
--      two published lists for 103). No current CBN or NIBSS code table was found (Q-028).
-- Left out, because no second source confirms a 3-digit code: Alpha Morgan, Alternative, Mint, Nova,
-- Parthian, Quest Merchant, Summit and Tatum. Microfinance and payment service banks are not covered.
-- Rows naming a bank that is not here get an "unknown bank" warning; they are not rejected.

insert into public.banks (code, name, aliases) values
  -- A: CBN table
  ('011', 'First Bank of Nigeria',      '{"First Bank","FirstBank","FBN"}'),
  ('023', 'Citibank Nigeria',           '{"Citibank","Citi Bank","Citi"}'),
  ('032', 'Union Bank of Nigeria',      '{"Union Bank","UBN"}'),
  ('033', 'United Bank for Africa',     '{"UBA","UBA Bank"}'),
  ('035', 'Wema Bank',                  '{"Wema","ALAT","ALAT by Wema"}'),
  ('044', 'Access Bank',                '{"Access"}'),
  ('050', 'Ecobank Nigeria',            '{"Ecobank","Eco Bank"}'),
  ('057', 'Zenith Bank',                '{"Zenith"}'),
  ('058', 'Guaranty Trust Bank',        '{"GTBank","GTB","GT Bank","GTCO","Guaranty Trust"}'),
  ('068', 'Standard Chartered Bank',    '{"Standard Chartered"}'),
  ('070', 'Fidelity Bank',              '{"Fidelity"}'),
  ('076', 'Polaris Bank',               '{"Polaris"}'),
  ('082', 'Keystone Bank',              '{"Keystone"}'),
  ('214', 'First City Monument Bank',   '{"FCMB","FCMB Bank"}'),
  ('215', 'Unity Bank',                 '{"Unity"}'),
  ('221', 'Stanbic IBTC Bank',          '{"Stanbic IBTC","Stanbic","Stanbic Bank"}'),
  ('232', 'Sterling Bank',              '{"Sterling"}'),
  -- B: third-party lists
  ('100', 'SunTrust Bank',              '{"SunTrust","Sun Trust Bank"}'),
  ('101', 'Providus Bank',              '{"Providus"}'),
  ('102', 'Titan Trust Bank',           '{"Titan Trust","Titan Bank"}'),
  ('103', 'Globus Bank',                '{"Globus"}'),
  ('104', 'Parallex Bank',              '{"Parallex"}'),
  ('105', 'PremiumTrust Bank',          '{"PremiumTrust","Premium Trust Bank","Premium Trust"}'),
  ('106', 'Signature Bank',             '{"Signature"}'),
  ('107', 'Optimus Bank',               '{"Optimus"}'),
  ('301', 'Jaiz Bank',                  '{"Jaiz"}'),
  ('302', 'TAJBank',                    '{"TAJ","TAJ Bank"}'),
  ('303', 'Lotus Bank',                 '{"Lotus"}'),
  ('501', 'FSDH Merchant Bank',         '{"FSDH"}'),
  ('502', 'Rand Merchant Bank',         '{"RMB"}'),
  ('559', 'Coronation Merchant Bank',   '{"Coronation","Coronation Bank"}'),
  ('562', 'Greenwich Bank',             '{"Greenwich","Greenwich Merchant Bank"}')
on conflict (code) do nothing;

-- Should return 32 on a new project.
select count(*) as active_banks from public.banks where active;
