import utils.session
import pandas as pd
import requests
import xml.etree.ElementTree as ET
import uuid

TALLY_URL = "http://localhost:9000"
COMPANY = "H K PARAKHIYA"

df = pd.read_csv("purchase.csv")


# -----------------------------
# Fetch GSTIN → Ledger Mapping
# -----------------------------
def fetch_gstin_ledgers():

    xml = f"""
<ENVELOPE>
 <HEADER>
  <VERSION>1</VERSION>
  <TALLYREQUEST>Export</TALLYREQUEST>
  <TYPE>Collection</TYPE>
  <ID>LedgerGSTCollection</ID>
 </HEADER>

 <BODY>
  <DESC>

   <STATICVARIABLES>
    <SVCURRENTCOMPANY>{COMPANY}</SVCURRENTCOMPANY>
    <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
   </STATICVARIABLES>

   <TDL>
    <TDLMESSAGE>

     <COLLECTION NAME="LedgerGSTCollection">
      <TYPE>Ledger</TYPE>
      <FETCH>Name, PartyGSTIN</FETCH>
     </COLLECTION>

    </TDLMESSAGE>
   </TDL>

  </DESC>
 </BODY>
</ENVELOPE>
"""

    headers = {"Content-Type": "application/xml"}

    response = requests.post(TALLY_URL, data=xml, headers=headers)

    root = ET.fromstring(response.text)

    gst_map = {}

    for ledger in root.iter("LEDGER"):

        name = ledger.attrib.get("NAME")
        gst = ledger.find("PARTYGSTIN")

        if name and gst is not None and gst.text:
            gst_map[gst.text.strip()] = name.strip()

    print(f"Loaded {len(gst_map)} GSTIN ledgers")

    return gst_map


# -----------------------------
# Generate Voucher XML
# -----------------------------
def generate_xml(row, party_name):

    # date = pd.to_datetime(row["Date"]).strftime("%Y%m%d")
    date = pd.to_datetime(row["Date"], dayfirst=True).strftime("%Y%m%d")

    purchase = round(float(row["Amount"]), 2)
    cgst = round(float(row["CGST"]), 2)
    sgst = round(float(row["SGST"]), 2)

    calculated_total = purchase + cgst + sgst
    total = round(calculated_total, 2)

    roundoff = round(total - calculated_total, 2)


    if roundoff >= 0:
        ro_positive = "Yes"
        ro_amount = -roundoff
    else:
        ro_positive = "No"
        ro_amount = abs(roundoff)

    total = purchase + cgst + sgst + roundoff

    guid = str(uuid.uuid4())

    xml = f"""
<ENVELOPE>
 <HEADER>
  <TALLYREQUEST>Import Data</TALLYREQUEST>
 </HEADER>

 <BODY>
  <IMPORTDATA>

   <REQUESTDESC>
    <REPORTNAME>Vouchers</REPORTNAME>

    <STATICVARIABLES>
     <SVCURRENTCOMPANY>{COMPANY}</SVCURRENTCOMPANY>
    </STATICVARIABLES>

   </REQUESTDESC>


   <REQUESTDATA>

    <TALLYMESSAGE xmlns:UDF="TallyUDF">

     <VOUCHER VCHTYPE="Purchase" ACTION="Create" OBJVIEW="Invoice Voucher View">

      <DATE>{date}</DATE>
      <GUID>{guid}</GUID>

      <VOUCHERTYPENAME>Purchase</VOUCHERTYPENAME>
      <VOUCHERNUMBER>{row["VoucherNo"]}</VOUCHERNUMBER>
      <REFERENCE>{row["VoucherNo"]}</REFERENCE>

      <PARTYLEDGERNAME>{party_name}</PARTYLEDGERNAME>
      <PARTYNAME>{party_name}</PARTYNAME>
      <PARTYGSTIN>{row["GSTIN"]}</PARTYGSTIN>

      <PERSISTEDVIEW>Invoice Voucher View</PERSISTEDVIEW>
      <ISINVOICE>Yes</ISINVOICE>

      <!-- Inventory -->

      <ALLINVENTORYENTRIES.LIST>

       <STOCKITEMNAME>{row["ItemName"]}</STOCKITEMNAME>
       <ISDEEMEDPOSITIVE>Yes</ISDEEMEDPOSITIVE>
       <AMOUNT>-{purchase:.2f}</AMOUNT>

       <ACCOUNTINGALLOCATIONS.LIST>

        <LEDGERNAME>Material Purcahse</LEDGERNAME>
        <ISDEEMEDPOSITIVE>Yes</ISDEEMEDPOSITIVE>
        <AMOUNT>-{purchase:.2f}</AMOUNT>

       </ACCOUNTINGALLOCATIONS.LIST>

      </ALLINVENTORYENTRIES.LIST>

      <!-- Party -->

      <LEDGERENTRIES.LIST>

       <LEDGERNAME>{party_name}</LEDGERNAME>
       <ISDEEMEDPOSITIVE>No</ISDEEMEDPOSITIVE>
       <ISPARTYLEDGER>Yes</ISPARTYLEDGER>
       <AMOUNT>{total:.2f}</AMOUNT>

      </LEDGERENTRIES.LIST>

      <!-- CGST -->

      <LEDGERENTRIES.LIST>

       <LEDGERNAME>Central Tax</LEDGERNAME>
       <ISDEEMEDPOSITIVE>Yes</ISDEEMEDPOSITIVE>
       <AMOUNT>-{cgst:.2f}</AMOUNT>

      </LEDGERENTRIES.LIST>

      <!-- SGST -->

      <LEDGERENTRIES.LIST>

       <LEDGERNAME>State Tax</LEDGERNAME>
       <ISDEEMEDPOSITIVE>Yes</ISDEEMEDPOSITIVE>
       <AMOUNT>-{sgst:.2f}</AMOUNT>

      </LEDGERENTRIES.LIST>

      <!-- Round Off -->

        <LEDGERENTRIES.LIST>
         <LEDGERNAME>Round Off</LEDGERNAME>
         <ISDEEMEDPOSITIVE>{ro_positive}</ISDEEMEDPOSITIVE>
         <AMOUNT>{ro_amount:.2f}</AMOUNT>
        </LEDGERENTRIES.LIST>

     </VOUCHER>

    </TALLYMESSAGE>

   </REQUESTDATA>

  </IMPORTDATA>
 </BODY>
</ENVELOPE>
"""

    return xml


# -----------------------------
# Run Import
# -----------------------------
gst_map = fetch_gstin_ledgers()

for _, row in df.iterrows():

    gstin = row["GSTIN"]

    party_name = gst_map.get(gstin)

    if not party_name:
        print(f"GSTIN not found in Tally: {gstin}")
        continue

    xml_data = generate_xml(row, party_name)

    headers = {"Content-Type": "application/xml"}

    response = requests.post(TALLY_URL, data=xml_data, headers=headers)

    print(f"Voucher {row['VoucherNo']} -> {response.text}")