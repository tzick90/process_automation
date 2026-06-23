# SaaS Onboarding Accelerator

Automatisiertes Onboarding-Tool für einen B2B-SaaS-Marktplatz. Das Notebook lädt Kundendaten aus Salesforce, berechnet den jeweiligen E-Mail-Versandstatus und versendet personalisierte Onboarding-Erinnerungen per SMTP. Am Ende wird eine vollständige Versandzusammenfassung ausgegeben.

---

## Akteure

| Rolle | Beschreibung |
|---|---|
| **Software-Anbieter** | Stellen Produkte auf dem Marktplatz bereit |
| **IT-Partner** | Beraten und betreuen Unternehmenskunden |
| **Unternehmenskunden** | Registrieren sich und werden ongeboardet |

---

## Voraussetzungen

```bash
pip install simple-salesforce pandas numpy
```

### Umgebungsvariablen

Folgende Variablen müssen gesetzt sein, bevor das Notebook ausgeführt wird:

| Variable | Beschreibung |
|---|---|
| `SF_USERNAME` | Salesforce-Benutzername |
| `SF_PASSWORD` | Salesforce-Passwort |
| `SF_TOKEN` | Salesforce Security Token |
| `SMTP_PASSWORD` | Passwort für den SMTP-Mailversand |

```bash
export SF_USERNAME="user@example.com"
export SF_PASSWORD="..."
export SF_TOKEN="..."
export SMTP_PASSWORD="..."
```

---

## Aufbau

### Modul 1 — Datenabruf aus Salesforce

Verbindet sich mit der Salesforce-API (`simple_salesforce`) und lädt drei Objekte per SOQL:

- **Contact** — registrierte Plattform-Nutzer (Anrede, Name, E-Mail, Präferenz)
- **Account** — Unternehmenskunden (Adresse, Aktivierungsdatum, Produkt)
- **Anbieter_Aktivitaet__c** — Produktnutzung je Unternehmenskunde (Connector-Schlüssel, Datenimport)

Optional: CSV-Exporte aus Salesforce können im Ordner `./tagesdaten/` abgelegt werden und werden automatisch mit den API-Daten zusammengeführt.

### Modul 2 — E-Mail-Fälle berechnen

Zwei unabhängige Versandzyklen werden pro Datensatz geprüft:

**Zyklus 1 – Aktivierungsschlüssel** (Unternehmenskunden ohne Aktivierung):

| Tag nach Registrierung | Aktion |
|---|---|
| Tag 6 | 1. Erinnerung per E-Mail |
| Tag 12 | 2. Erinnerung per E-Mail |
| Tag 18 | Telefonliste (kein weiterer E-Mail-Versand) |

**Zyklus 2 – Connector-Schlüssel** (Anbieter ohne Datenimport):

| Tag nach Connector-Eintrag | Aktion |
|---|---|
| Tag 42 | 1. Erinnerung per E-Mail |
| Tag 56 | 2. Erinnerung per E-Mail |
| Tag 70 | Info an Account-Team |

**Zyklus 3 – Guideline:**  
Sobald ein erster Datenimport vorliegt, wird automatisch eine Willkommens-E-Mail mit Produktanleitung ausgelöst.

### Modul 3 — E-Mails erstellen und versenden

Fünf HTML-E-Mail-Templates werden je nach Versandstatus und Empfänger-Präferenz befüllt:

| Template | Empfänger | Auslöser |
|---|---|---|
| `partner_aktivierung_1` | IT-Partner | Zyklus 1, 1. Erinnerung |
| `partner_aktivierung_2` | IT-Partner | Zyklus 1, 2. Erinnerung |
| `kunde_aktivierung_1` | Unternehmenskunde direkt | Zyklus 1 (ohne Partner) |
| `partner_connector_1` | IT-Partner | Zyklus 2, 1. Erinnerung |
| `partner_connector_2` | IT-Partner | Zyklus 2, 2. Erinnerung |
| `guideline_produktnutzung` | IT-Partner oder Kunde | Zyklus 3 |

**DRY_RUN-Modus:**  
Standardmäßig ist `DRY_RUN = True` gesetzt. E-Mails werden dann nur in der Konsole angezeigt, aber nicht versendet. Für echten Versand auf `False` setzen.

### Modul 4 — Salesforce aktualisieren

Nach dem Versand werden die Tracking-Felder (`versandzyklus`, `versanddatum`, `verschickt_wurde`) per PATCH zurück in Salesforce geschrieben — ebenfalls mit DRY_RUN-Schutz.

### Modul 5 — Versandzusammenfassung

Am Ende wird eine Zusammenfassung ausgegeben:

- Gesamtanzahl versendeter E-Mails
- Anzahl betroffener Unternehmenskunden und Software-Anbieter
- Aufschlüsselung nach E-Mail-Typ, Versandzyklus und Anbieter
- Detailansicht je Unternehmenskunde
- CSV-Export: `versandprotokoll_YYYYMMDD.csv`

---

## Konfiguration

Alle zentralen Parameter befinden sich in der Konfigurationszelle (Zelle 2):

| Parameter | Beschreibung |
|---|---|
| `ANBIETER_PRODUKT` | Label und Produktname je Software-Anbieter |
| `ANBIETER_URL` | Portal-URL je Software-Anbieter |
| `DIREKTPARTNER_DOMAINS` | E-Mail-Domains für automatische Partner-Erkennung |
| `DIREKTVERBINDUNG_ANBIETER` | Anbieter ohne Aktivierungsbrief-Zyklus |
| `AGENT_LIST` | Interne Onboarding-Team-Mitglieder (für E-Mail-Signatur) |
| `SMTP_CONFIG` | SMTP-Server, Port, Absender |
| `TAGESDATEN_FOLDER` | Pfad zu optionalen CSV-Tagesdaten |

---

## Dateien

| Datei | Beschreibung |
|---|---|
| `OnboardingAccelerator_v4.ipynb` | Jupyter Notebook (interaktiv, mit Ausgaben) |
| `OnboardingAccelerator_v4.py` | Python-Skript (für automatisierten Betrieb) |
| `./tagesdaten/*.csv` | Optionale tagesaktuelle CSV-Exporte aus Salesforce |
| `versandprotokoll_YYYYMMDD.csv` | Automatisch generierter Versandprotokoll-Export |
