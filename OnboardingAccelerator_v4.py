# # SaaS Onboarding Accelerator
# **Ziel:** Dieses Notebook lädt Onboarding-Daten aus Salesforce, berechnet den E-Mail-Versandstatus je Unternehmenskunden und verschickt personalisierte Onboarding-Erinnerungen. Am Ende wird eine vollständige Versandzusammenfassung generiert.
# 
# **Domain:** B2B-SaaS-Marktplatz — Akteure:
# - **Software-Anbieter** — stellen die Produkte auf dem Marktplatz bereit
# - **IT-Partner** — beraten und betreuen Unternehmenskunden
# - **Unternehmenskunden** — registrieren sich und müssen ongeboardet werden

# %pip install simple-salesforce pandas numpy smtplib

# ## 1. Bibliotheken importieren

import pandas as pd
import numpy as np
import os
import time
import datetime as dt
from datetime import datetime, timedelta
import re
import smtplib
import random
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from collections import defaultdict

from simple_salesforce import Salesforce

import warnings
warnings.filterwarnings('ignore')

print('Bibliotheken erfolgreich geladen.')

# ## 2. Konfiguration

# ── Tracking-Spaltennamen ──────────────────────────────────────────────────
TRACKING_COLUMNS = [
    'versandzyklus',
    'versanddatum',
    'verschickt_wurde',
    'anzahl_interaktionen',
    'ist_direktpartner',
]

# ── Identifier-Spalten in Tagesdaten ─────────────────────────────────────
COLUMN_INDICATORS = [
    'UUID_Plattform_User',
    'Anbieter_Aktivitaet_Name',
    'Unternehmenskunde_Name',
]

# ── Versandstatus-Werte ───────────────────────────────────────────────────
VERSAND_STATUS = [
    'initiere_versand',
    'erster_versand',
    'zweiter_versand',
    'telefonliste',
    'onboarding_abgeschlossen',
    'guideline_verschickt',
    'kein_versand_erwuenscht',
]

# ── Software-Anbieter: Direktverbindungsprodukte (ohne Aktivierungsbrief) ─
DIREKTVERBINDUNG_ANBIETER = ['ARG', 'BAR', 'CON', 'HAL', 'OTT', 'SDK', 'WUW', 'LKH', 'NUR']

# ── Internes Onboarding-Team ──────────────────────────────────────────────
AGENT_LIST = ['Alex Richter', 'Sandra Krause', 'Tobias Meier', 'Nina Hoffmann']
AGENT_SALUTATION = {
    'Alex Richter':   'Ihr',
    'Sandra Krause':  'Ihre',
    'Tobias Meier':   'Ihr',
    'Nina Hoffmann':  'Ihre',
}

# ── Direktpartner-Erkennungsliste (anhand E-Mail-Domain) ─────────────────
DIREKTPARTNER_DOMAINS = [
    'techconsult.de', 'itservice.de', 'digitalpro.com',
    'nexuspartner.de', 'cloudberater.de',
]

# ── Software-Anbieter: Label und Produktname ──────────────────────────────
ANBIETER_PRODUKT = {
    'techvision':    ['TechVision',    'WorkSpace-Manager'],
    'cloudpro':      ['CloudPro',      'WorkSpace-Manager'],
    'datasync':      ['DataSync',      'Projekt-Manager'],
    'flowsuite':     ['FlowSuite',     'Projekt-Manager'],
    'nexushr':       ['NexusHR',       'Projekt-Manager'],
    'continuos':     ['Continuos',     'Projekt-Manager'],
    'altesystems':   ['AlteSystems',   'Projekt-Manager'],
    'workconnect':   ['WorkConnect',   'WorkSpace-Manager'],
    'hditech':       ['HDITech',       'WorkSpace-Manager'],
    'hallecloud':    ['HalleCloud',    'Projekt-Manager'],
    'pixelbridge':   ['PixelBridge',   'WorkSpace-Manager'],
    'teamflow':      ['TeamFlow',      'Projekt-Manager'],
    'leanstack':     ['LeanStack',     'Projekt-Manager'],
    'agilityhub':    ['AgilityHub',    'Projekt-Manager'],
    'mvplatform':    ['MVPlatform',    'WorkSpace-Manager'],
    'connectwise':   ['ConnectWise',   'WorkSpace-Manager'],
    'softkey':       ['SoftKey',       'Projekt-Manager'],
    'digiboard':     ['DigiBoard',     'WorkSpace-Manager'],
    'zuriflow':      ['ZuriFlow',      'WorkSpace-Manager'],
    'gothapro':      ['GothaPro',      'Projekt-Manager'],
    'concordtech':   ['ConcordTech',   'Projekt-Manager'],
    'hogsuite':      ['HogSuite',      'HogConnect'],
    '':              ['', ''],
}

# ── Portal-URLs je Anbieter ───────────────────────────────────────────────
ANBIETER_URL = {
    'techvision':  'portal.techvision.io',
    'cloudpro':    'portal.cloudpro.io',
    'datasync':    'portal.datasync-manager.com',
    'flowsuite':   'app.flowsuite.de',
    'nexushr':     'portal.nexushr.de',
    'continuos':   'continuos-portal.com',
    'altesystems': 'altesystems.io',
    'workconnect': 'workconnect.net',
    'hditech':     'portal.hditech.de',
    'hallecloud':  'hallecloud.de',
    'pixelbridge': 'app.pixelbridge.io',
    'teamflow':    'portal.teamflow.de',
    'leanstack':   'portal.leanstack.io',
    'agilityhub':  'agilityhub.cloud',
    'mvplatform':  'portal.mvplatform.de',
    'connectwise': 'connectwise.portal.io',
    'softkey':     'portal.softkey.de',
    'digiboard':   'app.digiboard.io',
    'zuriflow':    'portal.zuriflow.de',
    'gothapro':    'portal.gothapro.de',
    'concordtech': 'portal.concordtech.de',
    'hogsuite':    'hogsuite.connect.io',
    '':            '',
}

# ── SMTP-Konfiguration ────────────────────────────────────────────────────
SMTP_CONFIG = {
    'host':     'smtp.example.com',
    'port':     587,
    'user':     'onboarding@saas-marketplace.com',
    'password': os.environ.get('SMTP_PASSWORD', ''),
    'sender':   'onboarding@saas-marketplace.com',
    'reply_to': 'support@saas-marketplace.com',
}

# ── Tagesaktuelle Daten: Ordnerpfad ──────────────────────────────────────
TAGESDATEN_FOLDER = './tagesdaten'

print('Konfiguration geladen.')

# ---
# ## Modul 1 — Datenabruf aus Salesforce

# ── Salesforce-Verbindung ─────────────────────────────────────────────────
sf = Salesforce(
    username=os.environ.get('SF_USERNAME'),
    password=os.environ.get('SF_PASSWORD'),
    security_token=os.environ.get('SF_TOKEN'),
    domain='login',  # 'test' für Sandbox
)

def soql_to_df(soql: str) -> pd.DataFrame:
    """Führt eine SOQL-Abfrage aus und gibt ein DataFrame zurück."""
    result = sf.query_all(soql)
    records = result['records']
    df = pd.DataFrame(records).drop(columns=['attributes'], errors='ignore')
    return df

print('Salesforce-Verbindung hergestellt.')

# ── Objekt 1: Plattform-Kontakte (registrierte User) ──────────────────────
soql_kontakte = """
    SELECT
        Id                        AS UUID_Plattform_User,
        Salutation                AS Anrede,
        FirstName                 AS Vorname,
        LastName                  AS Nachname,
        Email,
        Onboarding_Praeferenz__c  AS Nutzungspraeferenz,
        AccountId                 AS Erstellt_durch_Account,
        CreatedDate               AS Erstelldatum_Plattform
    FROM Contact
    WHERE Plattform_Registriert__c = true
"""

# ── Objekt 2: Unternehmenskunden (Accounts) ────────────────────────────────
soql_accounts = """
    SELECT
        Id                              AS UUID_Unternehmenskunde,
        Name                            AS Unternehmenskunde_Name,
        BillingStreet                   AS Strasse,
        BillingPostalCode               AS Postleitzahl,
        BillingCity                     AS Stadt,
        Erstellt_durch_User__c          AS Erstellt_durch_Plattform_User,
        Plattform_Erstelldatum__c       AS Erstelldatum_Plattform,
        Initial_Aktiviert_Am__c         AS Initial_Aktiviert_Am,
        Initiales_Produkt__c            AS Initiales_Produkt,
        Connector_Schluessel_Am__c      AS Connector_Schluessel_Am
    FROM Account
    WHERE Plattform_Registriert__c = true
"""

# ── Objekt 3: Anbieter-Aktivität (Produktnutzung je Unternehmenskunde) ────
soql_anbieter_aktivitaet = """
    SELECT
        AccountId                           AS UUID_Unternehmenskunde,
        Anbieter_Aktivitaet_Name__c         AS Anbieter_Aktivitaet_Name,
        Produktgeber__c                     AS Produktgeber,
        Connector_Schluessel_Am__c          AS Connector_Schluessel_Am,
        Erster_Datenimport__c               AS Erster_Datenimport,
        Aktive_Lizenzen_Gesamt__c           AS Aktive_Lizenzen_Gesamt
    FROM Anbieter_Aktivitaet__c
"""

df_kontakte       = soql_to_df(soql_kontakte)
df_accounts       = soql_to_df(soql_accounts)
df_anbieter_akt   = soql_to_df(soql_anbieter_aktivitaet)

# Datum-Spalten normalisieren
for col in ['Erstelldatum_Plattform']:
    df_kontakte[col] = pd.to_datetime(df_kontakte[col], errors='coerce').dt.date

for col in ['Erstelldatum_Plattform', 'Initial_Aktiviert_Am']:
    df_accounts[col] = pd.to_datetime(df_accounts[col], errors='coerce').dt.date

for col in ['Connector_Schluessel_Am', 'Erster_Datenimport']:
    df_anbieter_akt[col] = pd.to_datetime(df_anbieter_akt[col], errors='coerce').dt.date

print(f'Kontakte geladen:            {len(df_kontakte):>5}')
print(f'Unternehmenskunden geladen:  {len(df_accounts):>5}')
print(f'Anbieter-Aktivität geladen:  {len(df_anbieter_akt):>5}')

display(df_kontakte.head(2), df_accounts.head(2), df_anbieter_akt.head(2))

# ### 1.1 Tracking-Spalten initialisieren (falls nicht vorhanden)

def init_tracking_columns(df: pd.DataFrame, table_type: str) -> pd.DataFrame:
    """
    Fügt fehlende Tracking-Spalten hinzu.
    table_type: 'kontakt' | 'account' | 'anbieter'
    """
    suffix = f'_{table_type}'

    defaults = {
        'versandzyklus':       ('initiere_versand',  str),
        'versanddatum':        (np.nan,              object),
        'verschickt_wurde':    ('nichts_verschickt', str),
        'anzahl_interaktionen': (0,                  int),
        'ist_direktpartner':   ('nein',              str),
    }

    for col, (default, dtype) in defaults.items():
        col_name = col + suffix
        if col_name not in df.columns:
            df[col_name] = default
            if dtype != object:
                df[col_name] = df[col_name].astype(dtype)
            print(f'  + Spalte hinzugefügt: {col_name}')
        else:
            print(f'  ✓ Spalte vorhanden:   {col_name}')

    # Direktpartner-Flag anhand E-Mail-Domain setzen
    if table_type == 'kontakt' and 'Email' in df.columns:
        df['ist_direktpartner_kontakt'] = np.where(
            df['Email'].str.contains('|'.join(DIREKTPARTNER_DOMAINS), case=False, na=False),
            'ja', 'nein'
        )

    return df


df_kontakte     = init_tracking_columns(df_kontakte,     'kontakt')
df_accounts     = init_tracking_columns(df_accounts,     'account')
df_anbieter_akt = init_tracking_columns(df_anbieter_akt, 'anbieter')

print('\nTracking-Spalten initialisiert.')

# ### 1.2 Tagesaktuelle Daten laden (CSV-Export aus Salesforce)

tagesdaten: dict[str, pd.DataFrame] = {}

if os.path.isdir(TAGESDATEN_FOLDER):
    csv_files = [f for f in os.listdir(TAGESDATEN_FOLDER) if f.endswith('.csv')]
    for file in csv_files:
        path = os.path.join(TAGESDATEN_FOLDER, file)
        df_tag = pd.read_csv(path, sep=';', encoding='ISO-8859-1')
        tagesdaten[file] = df_tag
        print(f'  Geladen: {file} ({len(df_tag)} Zeilen)')
else:
    print(f'Ordner nicht gefunden: {TAGESDATEN_FOLDER} — übersprungen.')

print(f'\n{len(tagesdaten)} Tagesdatei(en) geladen.')

# ── Tagesdaten mit Salesforce-Daten zusammenführen ────────────────────────
# Jede CSV wird anhand der Leitpalte dem passenden Salesforce-Objekt zugeordnet
# und dann per concat + drop_duplicates mit den bestehenden Daten zusammengeführt.

combined: dict[str, pd.DataFrame] = {
    'kontakt':   df_kontakte.copy(),
    'account':   df_accounts.copy(),
    'anbieter':  df_anbieter_akt.copy(),
}

for filename, df_tag in tagesdaten.items():
    cols = set(df_tag.columns)

    if 'UUID_Plattform_User' in cols:
        key = 'kontakt'
        df_tag['Erstelldatum_Plattform'] = pd.to_datetime(df_tag.get('Erstelldatum_Plattform'), errors='coerce').dt.date
    elif 'Anbieter_Aktivitaet_Name' in cols:
        key = 'anbieter'
        for c in ['Connector_Schluessel_Am', 'Erster_Datenimport']:
            if c in df_tag.columns:
                df_tag[c] = pd.to_datetime(df_tag[c], errors='coerce').dt.date
    elif 'Unternehmenskunde_Name' in cols:
        key = 'account'
        for c in ['Erstelldatum_Plattform', 'Initial_Aktiviert_Am']:
            if c in df_tag.columns:
                df_tag[c] = pd.to_datetime(df_tag[c], errors='coerce').dt.date
    else:
        print(f'  Unbekannte Struktur in {filename} — übersprungen.')
        continue

    # Fehlende Spalten im Tagesdaten-DF auffüllen
    for col in combined[key].columns:
        if col not in df_tag.columns:
            df_tag[col] = np.nan

    combined[key] = pd.concat(
        [combined[key], df_tag[combined[key].columns]], ignore_index=True
    ).drop_duplicates(keep='first')

    print(f'  {filename} → "{key}" zusammengeführt ({len(combined[key])} Zeilen gesamt)')

print('\nZusammenführung abgeschlossen.')
for k, df_ in combined.items():
    display(f'{k}: {len(df_)} Zeilen', df_.head(1))

# ---
# ## Modul 2 — E-Mail-Fälle berechnen

TODAY = dt.datetime.now().date()

# ── 2.1 Unternehmenskunden: Aktivierungsschlüssel-Erinnerung ─────────────
# Versandlogik:
#   Tag  6 nach Registrierung → erster_versand
#   Tag 12                    → zweiter_versand
#   Tag 18                    → telefonliste (kein weiterer E-Mail-Versand)

df_acc = combined['account'].copy()

df_ohne_aktivierung = df_acc[df_acc['Initial_Aktiviert_Am'].isna()].copy()
df_mit_aktivierung  = df_acc[df_acc['Initial_Aktiviert_Am'].notna()].copy()


def berechne_aktivierungsstatus(row: pd.Series) -> pd.Series:
    erstellt = pd.to_datetime(row['Erstelldatum_Plattform']).date() if pd.notna(row['Erstelldatum_Plattform']) else None
    if erstellt is None:
        return row

    zyklus = row.get('versandzyklus_account', 'initiere_versand')

    if (erstellt + timedelta(days=6)) <= TODAY and zyklus == 'initiere_versand':
        row['versandzyklus_account']    = 'erster_versand'
        row['verschickt_wurde_account'] = 'Erinnerung_Aktivierungsschluessel'
        row['versanddatum_account']     = TODAY.strftime('%d.%m.%Y')

    elif (erstellt + timedelta(days=12)) <= TODAY and zyklus == 'erster_versand':
        row['versandzyklus_account']    = 'zweiter_versand'
        row['verschickt_wurde_account'] = 'Erinnerung_Aktivierungsschluessel'
        row['versanddatum_account']     = TODAY.strftime('%d.%m.%Y')

    elif (erstellt + timedelta(days=18)) <= TODAY and zyklus == 'zweiter_versand':
        row['versandzyklus_account']    = 'telefonliste'
        row['verschickt_wurde_account'] = 'Erinnerung_Aktivierungsschluessel'
        row['versanddatum_account']     = TODAY.strftime('%d.%m.%Y')

    return row


df_ohne_aktivierung = df_ohne_aktivierung.apply(berechne_aktivierungsstatus, axis=1)
df_mit_aktivierung['versandzyklus_account'] = 'Aktivierungsschluessel_eingetragen'

df_accounts_final = pd.concat([df_mit_aktivierung, df_ohne_aktivierung], ignore_index=True)

print(f'Accounts ohne Aktivierung: {len(df_ohne_aktivierung)}')
print(f'Accounts mit Aktivierung:  {len(df_mit_aktivierung)}')
display(df_accounts_final['versandzyklus_account'].value_counts())

# ── 2.2 Anbieter-Aktivität: Connector-Schlüssel-Erinnerung ───────────────
# Versandlogik:
#   Tag 42 nach Connector-Schlüssel-Eingabe → erster_versand
#   Tag 56                                  → zweiter_versand
#   Tag 70                                  → info_an_account_team

df_anb = combined['anbieter'].copy()

# Nur Unternehmenskunden mit eingetragenem Connector-Schlüssel (oder HogSuite)
df_anb_relevant = df_anb[
    df_anb['Connector_Schluessel_Am'].notna() |
    (df_anb['Produktgeber'].str.lower() == 'hogsuite')
].copy()

df_ohne_import = df_anb_relevant[df_anb_relevant['Erster_Datenimport'].isna()].copy()
df_mit_import  = df_anb_relevant[df_anb_relevant['Erster_Datenimport'].notna()].copy()


def berechne_connector_status(row: pd.Series) -> pd.Series:
    connector_am = pd.to_datetime(row['Connector_Schluessel_Am']).date() if pd.notna(row['Connector_Schluessel_Am']) else None
    if connector_am is None:
        return row

    row['anzahl_interaktionen_anbieter'] = int(row.get('anzahl_interaktionen_anbieter', 0) or 0)
    zyklus = row.get('versandzyklus_anbieter', 'initiere_versand')

    if (connector_am + timedelta(days=42)) <= TODAY and zyklus == 'initiere_versand':
        row['versandzyklus_anbieter']    = 'erster_versand'
        row['verschickt_wurde_anbieter'] = 'Erinnerung_Connector_Schluessel'
        row['versanddatum_anbieter']     = TODAY.strftime('%d.%m.%Y')

    elif (connector_am + timedelta(days=56)) <= TODAY and zyklus == 'erster_versand':
        row['versandzyklus_anbieter']    = 'zweiter_versand'
        row['verschickt_wurde_anbieter'] = 'Erinnerung_Connector_Schluessel'
        row['versanddatum_anbieter']     = TODAY.strftime('%d.%m.%Y')

    elif (connector_am + timedelta(days=70)) <= TODAY and zyklus == 'zweiter_versand':
        row['versandzyklus_anbieter']    = 'info_an_account_team'
        row['verschickt_wurde_anbieter'] = 'Erinnerung_Connector_Schluessel'
        row['versanddatum_anbieter']     = TODAY.strftime('%d.%m.%Y')

    return row


def berechne_import_abschluss(row: pd.Series) -> pd.Series:
    if pd.notna(row['Erster_Datenimport']) and row.get('versandzyklus_anbieter') != 'onboarding_abgeschlossen':
        row['versandzyklus_anbieter']    = 'onboarding_abgeschlossen'
        row['verschickt_wurde_anbieter'] = 'Guideline_Produktnutzung'
        row['versanddatum_anbieter']     = TODAY.strftime('%d.%m.%Y')
    return row


df_ohne_import = df_ohne_import.apply(berechne_connector_status,  axis=1)
df_mit_import  = df_mit_import.apply(berechne_import_abschluss,   axis=1)

df_anbieter_final = pd.concat([df_ohne_import, df_mit_import], ignore_index=True)

print(f'Anbieter ohne Datenimport: {len(df_ohne_import)}')
print(f'Anbieter mit Datenimport:  {len(df_mit_import)}')
display(df_anbieter_final['versandzyklus_anbieter'].value_counts())

# ### 2.3 Finale E-Mail-Liste zusammenführen

df_kontakte_clean = combined['kontakt'].copy()

# Umbenennen um Merge-Konflikte zu vermeiden
df_kontakte_clean = df_kontakte_clean.rename(columns={
    'UUID_Plattform_User':    'Erstellt_durch_Plattform_User',
    'Anrede':                 'Anrede_kontakt',
    'Vorname':                'Vorname_kontakt',
    'Nachname':               'Nachname_kontakt',
    'Email':                  'Email_kontakt',
    'Nutzungspraeferenz':     'Nutzungspraeferenz_kontakt',
    'Erstelldatum_Plattform': 'Erstelldatum_kontakt',
})

# Merge 1: Unternehmenskunden + Kontakte (Ersteller)
df_merge1 = df_accounts_final.merge(
    df_kontakte_clean,
    on='Erstellt_durch_Plattform_User',
    how='left'
).drop_duplicates(keep='first')

# Merge 2: + Anbieter-Aktivität
df_email_liste = df_merge1.merge(
    df_anbieter_final,
    on='UUID_Unternehmenskunde',
    how='left'
).drop_duplicates(keep='first')

print(f'Finale E-Mail-Liste: {len(df_email_liste)} Zeilen')
print(f'Spalten: {list(df_email_liste.columns)}')
display(df_email_liste.head(3))

# ── Fehlende Werte auffüllen (Map-Logik für doppelte Merges) ─────────────
for col in ['Anrede_kontakt', 'Vorname_kontakt', 'Nachname_kontakt', 'Email_kontakt']:
    if col + '_x' in df_email_liste.columns and col + '_y' in df_email_liste.columns:
        df_email_liste[col] = df_email_liste[col + '_x'].fillna(df_email_liste[col + '_y'])
        df_email_liste = df_email_liste.drop(columns=[col + '_x', col + '_y'], errors='ignore')

# Prüfen auf fehlende Empfänger-E-Mails
n_missing = df_email_liste['Email_kontakt'].isna().sum()
print(f'Zeilen ohne Empfänger-E-Mail: {n_missing}')
display(df_email_liste[['Unternehmenskunde_Name', 'Email_kontakt',
                         'versandzyklus_account', 'verschickt_wurde_account',
                         'versandzyklus_anbieter', 'verschickt_wurde_anbieter']].head(5))

# ---
# ## Modul 3 — E-Mails erstellen und versenden

# ── HTML-Rahmen ───────────────────────────────────────────────────────────
HTML_WRAPPER = """
<html><body style='font-family:Arial,sans-serif;font-size:14px;color:#333;'>
{body}
<br><hr style='border:none;border-top:1px solid #eee;'>
<p style='font-size:11px;color:#888;'>
  <b>{agent}</b> | Onboarding-Team | SaaS Marketplace GmbH<br>
  <a href='mailto:support@saas-marketplace.com'>support@saas-marketplace.com</a>
</p>
</body></html>
"""

def anrede_block(anrede: str, nachname: str) -> str:
    """Gibt eine passende Anredezeile zurück."""
    if anrede == 'Frau':
        return f'Sehr geehrte Frau {nachname},'
    elif anrede == 'Herr':
        return f'Sehr geehrter Herr {nachname},'
    else:
        return 'Guten Tag,'


def render_html(body_paragraphs: list[str], agent: str) -> str:
    """Baut die vollständige HTML-E-Mail zusammen."""
    body = ''.join(f'<p>{p}</p>' for p in body_paragraphs)
    return HTML_WRAPPER.format(body=body, agent=agent)


# ── E-Mail-Textbausteine ─────────────────────────────────────────────────
def get_email_body(status: str, v: dict, anbieter: str) -> tuple[list[str], str]:
    """
    Gibt (paragraph_list, subject) für den jeweiligen Versandstatus zurück.
    v = variables-Dictionary mit Empfänger- und Kundendaten.
    """
    label    = ANBIETER_PRODUKT.get(anbieter, ['', ''])[0]
    produkt  = ANBIETER_PRODUKT.get(anbieter, ['', ''])[1]
    portal   = ANBIETER_URL.get(anbieter, '')
    uk_name  = v.get('unternehmenskunde_name', '')
    uk_id    = v.get('unternehmenskunde_id', '')
    datum    = v.get('erstelldatum', '')

    templates = {

        # ── Aktivierungsschlüssel 1. Erinnerung (an IT-Partner) ──────────
        'partner_aktivierung_1': (
            [
                f'vielen Dank für die Registrierung Ihres Unternehmenskunden <b>{uk_name}</b> im {label}-{produkt}.',
                'Die Registrierung ist leider noch nicht vollständig abgeschlossen.',
                f'Ihr Unternehmenskunde hat bisher den Aktivierungsschlüssel noch nicht eingetragen, '
                f'den wir zu Sicherheitszwecken per Post an die hinterlegte Adresse gesendet haben:',
                f'<b>{uk_name}</b><br>{v.get("strasse", "")} <br>{v.get("plz", "")} {v.get("stadt", "")}',
                f'Ihr Unternehmenskunde kann den Schlüssel direkt im Portal eingeben:<ol>'
                f'<li><a href="https://{portal}/login">Jetzt einloggen</a></li>'
                f'<li><a href="https://{portal}/kunden/aktivieren">Jetzt {uk_name} aktivieren</a></li>'
                f'</ol>',
                'Bei Fragen stehen wir Ihnen gerne zur Verfügung.',
            ],
            f'Registrierung Ihres Unternehmenskunden {uk_name} im {label}-{produkt} vom {datum}.',
        ),

        # ── Aktivierungsschlüssel 2. Erinnerung (an IT-Partner) ──────────
        'partner_aktivierung_2': (
            [
                f'vor einigen Tagen haben wir Sie bereits an die ausstehende Aktivierung '
                f'Ihres Unternehmenskunden <b>{uk_name}</b> im {label}-{produkt} erinnert.',
                'Die Registrierung ist weiterhin unvollständig.',
                f'Helfen Sie Ihrem Unternehmenskunden dabei, den Aktivierungsschlüssel '
                f'unter folgendem Link einzutragen: '
                f'<a href="https://{portal}/kunden/aktivieren">Jetzt aktivieren</a>.',
                'Für Unterstützung stehen wir Ihnen gerne zur Verfügung.',
            ],
            f'2. Erinnerung: Aktivierung Ihres Unternehmenskunden {uk_name} im {label}-{produkt}.',
        ),

        # ── Aktivierungsschlüssel 1. Erinnerung (direkt an Unternehmenskunden) ──
        'kunde_aktivierung_1': (
            [
                f'am {datum} haben Sie die <b>{uk_name}</b> im {label}-{produkt} registriert.',
                'Um die Plattform vollständig nutzen zu können, ist die einmalige Eingabe '
                'des Aktivierungsschlüssels erforderlich, den wir per Post an Sie gesendet haben.',
                f'So gehen Sie vor:<ol>'
                f'<li><a href="https://{portal}/login">Im Portal einloggen</a></li>'
                f'<li><a href="https://{portal}/kunden/aktivieren">Aktivierungsschlüssel eingeben</a></li>'
                f'</ol>',
                'Bei Fragen helfen wir Ihnen gerne weiter.',
            ],
            f'Ihre Registrierung der {uk_name} im {label}-{produkt} vom {datum}.',
        ),

        # ── Connector-Schlüssel 1. Erinnerung (an IT-Partner) ────────────
        'partner_connector_1': (
            [
                f'Ihr Unternehmenskunde <b>{uk_name}</b> hat sich bereits erfolgreich aktiviert.',
                f'Nun fehlt noch der Connector-Schlüssel von <b>{label}</b>, damit die Daten '
                f'digital übermittelt werden können.',
                f'Den Connector-Schlüssel finden Sie auf jedem bestehenden Lizenzvertrag '
                f'von {label}.',
                f'Connector-Schlüssel eingeben:<ol>'
                f'<li><a href="https://{portal}/login">Jetzt einloggen</a></li>'
                f'<li><a href="https://{portal}/uebersicht/{uk_id}/connector">Schlüssel eintragen</a></li>'
                f'</ol>',
            ],
            f'Erinnerung: Connector-Schlüssel für {uk_name} bei {label} fehlt noch.',
        ),

        # ── Connector-Schlüssel 2. Erinnerung (an IT-Partner) ────────────
        'partner_connector_2': (
            [
                f'vor einigen Tagen haben wir Sie an den fehlenden Connector-Schlüssel '
                f'für <b>{uk_name}</b> erinnert.',
                'Ohne diesen Schlüssel kann der Datenimport nicht abgeschlossen werden.',
                f'Bitte tragen Sie den Connector-Schlüssel hier ein: '
                f'<a href="https://{portal}/uebersicht/{uk_id}/connector">Jetzt eintragen</a>.',
                'Benötigen Sie Unterstützung? Unser Team hilft Ihnen gerne weiter.',
            ],
            f'2. Erinnerung: Connector-Schlüssel für {uk_name} – wir helfen gerne.',
        ),

        # ── Datenimport abgeschlossen: Willkommens-Guideline ─────────────
        'guideline_produktnutzung': (
            [
                f'herzlichen Glückwunsch! Ihre Lizenzdaten der <b>{uk_name}</b> '
                f'wurden erfolgreich in den {label}-{produkt} importiert.',
                f'Ab sofort können Sie alle Verträge digital verwalten, Änderungen melden '
                f'und Berichte direkt aus dem Portal abrufen.',
                f'Damit Sie sofort durchstarten können, finden Sie unsere Schritt-für-Schritt-Anleitung '
                f'im Anhang dieser E-Mail.',
                f'Über diesen Link gelangen Sie direkt zu Ihrer Übersicht: '
                f'<a href="https://{portal}/uebersicht/{uk_id}">Zur Übersicht</a>.',
                'Willkommen im digitalen Lizenzverwaltung!',
            ],
            f'Herzlich willkommen! Ihre Daten der {uk_name} wurden erfolgreich importiert.',
        ),
    }

    return templates.get(status, ([], 'KEIN BETREFF'))

print('E-Mail-Bausteine geladen.')

# ── SMTP-Versandfunktion ──────────────────────────────────────────────────
def send_email(to: str, subject: str, html_body: str, dry_run: bool = True) -> bool:
    """
    Versendet eine HTML-E-Mail via SMTP.
    dry_run=True: E-Mail wird nur angezeigt, nicht versendet.
    """
    if dry_run:
        print(f'  [DRY RUN] An: {to} | Betreff: {subject}')
        return True

    msg = MIMEMultipart('alternative')
    msg['Subject'] = subject
    msg['From']    = SMTP_CONFIG['sender']
    msg['To']      = to
    msg['Reply-To'] = SMTP_CONFIG['reply_to']
    msg.attach(MIMEText(html_body, 'html'))

    try:
        with smtplib.SMTP(SMTP_CONFIG['host'], SMTP_CONFIG['port']) as server:
            server.ehlo()
            server.starttls()
            server.login(SMTP_CONFIG['user'], SMTP_CONFIG['password'])
            server.sendmail(SMTP_CONFIG['sender'], to, msg.as_string())
        return True
    except Exception as e:
        print(f'  FEHLER beim Versand an {to}: {e}')
        return False


print('Versandfunktion bereit.')

# ── Hauptschleife: E-Mails für alle relevanten Zeilen erstellen ───────────
# dry_run=True → nur Vorschau; auf False setzen für echten Versand
DRY_RUN = True

versand_protokoll = []  # Protokoll für die Zusammenfassung

df_send = df_email_liste.copy()

for _, row in df_send.iterrows():

    # Pflichtfelder prüfen
    if pd.isna(row.get('Email_kontakt')):
        continue
    if pd.isna(row.get('Nutzungspraeferenz_kontakt')):
        continue

    anbieter    = str(row.get('Produktgeber', '')).lower().strip()
    praeferenz  = str(row.get('Nutzungspraeferenz_kontakt', '')).strip()
    anrede      = str(row.get('Anrede_kontakt', '')).strip()
    nachname    = str(row.get('Nachname_kontakt', '')).strip()

    variables = {
        'unternehmenskunde_name': row.get('Unternehmenskunde_Name', ''),
        'unternehmenskunde_id':   row.get('UUID_Unternehmenskunde', ''),
        'strasse':                row.get('Strasse', ''),
        'plz':                    row.get('Postleitzahl', ''),
        'stadt':                  row.get('Stadt', ''),
        'erstelldatum':           str(row.get('Erstelldatum_Plattform', '')),
    }

    # Versandstatus aus beiden Tracking-Spalten ermitteln
    zyklus_acc  = str(row.get('versandzyklus_account',    '')).strip()
    gesendet_acc = str(row.get('verschickt_wurde_account', '')).strip()
    zyklus_anb  = str(row.get('versandzyklus_anbieter',    '')).strip()
    gesendet_anb = str(row.get('verschickt_wurde_anbieter', '')).strip()

    body_status = None

    # ── Regelwerk: welcher E-Mail-Baustein passt? ─────────────────────────
    is_partner = praeferenz in ['IT-Partner', 'Dienstleister']
    is_kunde   = praeferenz in ['Unternehmenskunde', 'Arbeitgeber']

    if gesendet_acc == 'Erinnerung_Aktivierungsschluessel' and zyklus_acc == 'erster_versand':
        body_status = 'partner_aktivierung_1' if is_partner else 'kunde_aktivierung_1'

    elif gesendet_acc == 'Erinnerung_Aktivierungsschluessel' and zyklus_acc == 'zweiter_versand':
        body_status = 'partner_aktivierung_2' if is_partner else 'kunde_aktivierung_1'

    elif gesendet_anb == 'Erinnerung_Connector_Schluessel' and zyklus_anb == 'erster_versand':
        body_status = 'partner_connector_1' if is_partner else None

    elif gesendet_anb == 'Erinnerung_Connector_Schluessel' and zyklus_anb == 'zweiter_versand':
        body_status = 'partner_connector_2' if is_partner else None

    elif gesendet_anb == 'Guideline_Produktnutzung' and zyklus_anb == 'onboarding_abgeschlossen':
        body_status = 'guideline_produktnutzung'

    if body_status is None:
        continue  # kein Versand für diese Zeile

    paragraphs, subject = get_email_body(body_status, variables, anbieter)
    if not paragraphs:
        continue

    agent     = random.choice(AGENT_LIST)
    anrede_ln = anrede_block(anrede, nachname)
    html_body = render_html([anrede_ln] + paragraphs, agent)

    erfolg = send_email(
        to=row['Email_kontakt'],
        subject=subject,
        html_body=html_body,
        dry_run=DRY_RUN,
    )

    if erfolg:
        versand_protokoll.append({
            'unternehmenskunde':   variables['unternehmenskunde_name'],
            'email':               row['Email_kontakt'],
            'praeferenz':          praeferenz,
            'anbieter':            anbieter,
            'email_typ':           body_status,
            'versandzyklus':       zyklus_acc or zyklus_anb,
            'betreff':             subject,
            'versanddatum':        TODAY.strftime('%d.%m.%Y'),
            'agent':               agent,
            'status':              'gesendet' if not DRY_RUN else 'dry_run',
        })

    time.sleep(0.05)

df_protokoll = pd.DataFrame(versand_protokoll)
print(f'\nVersand abgeschlossen. {len(df_protokoll)} E-Mails verarbeitet.')

# ---
# ## Modul 4 — Salesforce aktualisieren

# ── Tracking-Felder in Salesforce zurückschreiben ─────────────────────────
# Für jede veränderte Zeile wird ein PATCH-Request an Salesforce gesendet.

def update_salesforce_tracking(df: pd.DataFrame, sf_object: str,
                                id_col: str, tracking_cols: list[str],
                                dry_run: bool = True):
    updated = 0
    for _, row in df.iterrows():
        record_id = row.get(id_col)
        if pd.isna(record_id):
            continue

        payload = {}
        for col in tracking_cols:
            if col in row.index and pd.notna(row[col]):
                sf_field = col.replace(' ', '_') + '__c'
                payload[sf_field] = row[col]

        if not payload:
            continue

        if dry_run:
            print(f'  [DRY RUN] {sf_object} {record_id}: {payload}')
        else:
            getattr(sf, sf_object).update(record_id, payload)

        updated += 1

    print(f'  {updated} Datensätze verarbeitet in {sf_object}.')


update_salesforce_tracking(
    df=df_accounts_final,
    sf_object='Account',
    id_col='UUID_Unternehmenskunde',
    tracking_cols=['versandzyklus_account', 'versanddatum_account', 'verschickt_wurde_account'],
    dry_run=DRY_RUN,
)

update_salesforce_tracking(
    df=df_anbieter_final,
    sf_object='Anbieter_Aktivitaet__c',
    id_col='UUID_Unternehmenskunde',
    tracking_cols=['versandzyklus_anbieter', 'versanddatum_anbieter', 'verschickt_wurde_anbieter'],
    dry_run=DRY_RUN,
)

# ---
# ## Modul 5 — Versandzusammenfassung

if df_protokoll.empty:
    print('Keine E-Mails versendet — Zusammenfassung nicht verfügbar.')
else:
    # ── 5.1 Gesamtübersicht ───────────────────────────────────────────────
    print('=' * 60)
    print(f'  VERSANDZUSAMMENFASSUNG  —  {TODAY.strftime("%d.%m.%Y")}')
    print('=' * 60)
    print(f'  E-Mails gesamt:   {len(df_protokoll)}')
    print(f'  Unternehmenskunden betroffen: {df_protokoll["unternehmenskunde"].nunique()}')
    print(f'  Software-Anbieter betroffen:  {df_protokoll["anbieter"].nunique()}')
    print()

if not df_protokoll.empty:
    # ── 5.2 Versand nach E-Mail-Typ ───────────────────────────────────────
    print('Versand nach E-Mail-Typ:')
    display(
        df_protokoll
        .groupby('email_typ')
        .agg(anzahl=('email', 'count'))
        .sort_values('anzahl', ascending=False)
        .reset_index()
        .rename(columns={'email_typ': 'E-Mail-Typ', 'anzahl': 'Anzahl'})
    )

if not df_protokoll.empty:
    # ── 5.3 Versand nach Versandzyklus ────────────────────────────────────
    print('Versand nach Versandzyklus:')
    display(
        df_protokoll
        .groupby('versandzyklus')
        .agg(anzahl=('email', 'count'))
        .sort_values('anzahl', ascending=False)
        .reset_index()
        .rename(columns={'versandzyklus': 'Versandzyklus', 'anzahl': 'Anzahl'})
    )

if not df_protokoll.empty:
    # ── 5.4 Versand nach Software-Anbieter ───────────────────────────────
    print('Versand nach Software-Anbieter:')
    display(
        df_protokoll
        .groupby('anbieter')
        .agg(anzahl=('email', 'count'))
        .sort_values('anzahl', ascending=False)
        .reset_index()
        .rename(columns={'anbieter': 'Software-Anbieter', 'anzahl': 'Anzahl'})
    )

if not df_protokoll.empty:
    # ── 5.5 Versand nach Unternehmenskunde ───────────────────────────────
    print('Versand je Unternehmenskunde:')
    display(
        df_protokoll
        .groupby('unternehmenskunde')
        .agg(
            anzahl_emails=('email', 'count'),
            email_typen=('email_typ', lambda x: ', '.join(sorted(set(x)))),
            anbieter=('anbieter', lambda x: ', '.join(sorted(set(x)))),
        )
        .sort_values('anzahl_emails', ascending=False)
        .reset_index()
        .rename(columns={
            'unternehmenskunde': 'Unternehmenskunde',
            'anzahl_emails':     'Anzahl E-Mails',
            'email_typen':       'E-Mail-Typen',
            'anbieter':          'Anbieter',
        })
    )

if not df_protokoll.empty:
    # ── 5.6 Vollständiges Versandprotokoll exportieren ────────────────────
    export_path = f'versandprotokoll_{TODAY.strftime("%Y%m%d")}.csv'
    df_protokoll.to_csv(export_path, index=False, sep=';', encoding='utf-8-sig')
    print(f'Versandprotokoll gespeichert: {export_path}')
    display(df_protokoll)
