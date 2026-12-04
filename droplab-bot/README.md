# DropLab™ Discord Bot

Bot Discord modulare per DropLab™, dedicato a prodotti digitali e configurazioni server Minecraft. Include gestione ruoli, benvenuto automatico, ticket avanzati con trascrizioni, recensioni in DM, catalogo, stato servizi, verifica clienti, auto-suggerimenti e integrazione Shopify per ordini e prodotti.

## Requisiti

- Python 3.10+
- `discord.py` 2.7.1 o superiore (richiesto per i modal persistenti registrati con `add_view`)
- Bot con **Server Members Intent** e **Message Content Intent** attivi
- Permesso **Administrator** richiesto. I canali ticket hanno overwrite espliciti solo per cliente e staff: il bot deve poterli gestire tramite Administrator
- Canali e categorie già esistenti creati manualmente
- Per l'integrazione Shopify: un'app personalizzata Shopify con Admin API token (opzionale, il bot funziona anche senza)

## Installazione

```bash
cd droplab-bot
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Su Linux/macOS:

```bash
source .venv/bin/activate
pip install -r requirements.txt
```

## Configurazione

Copia il file di esempio e compila `config.json`:

```bash
copy config.example.json config.json
```

Su Linux/macOS:

```bash
cp config.example.json config.json
```

Compila `config.json`:

| Voce | Descrizione |
| --- | --- |
| `token` | Token del bot Discord |
| `guild_id` | ID del server DropLab™ |
| `store_url` | Link Shopify dello store |
| `discount_code` | Codice sconto mostrato dal comando `/sconto` |
| `timezone` | Fuso orario per trascrizioni e timestamp |
| `shopify.shop_domain` | Dominio `*.myshopify.com` del tuo store |
| `shopify.admin_token` | Admin API access token Shopify (`shpat_...`) |
| `shopify.api_version` | Versione Admin API, ad esempio `2026-10` |
| `shopify.currency` | Valuta usata per i prezzi importati, ad esempio `EUR` |
| `canali.benvenuto` | Canale benvenuto esistente |
| `canali.catalogo` | Canale catalogo esistente |
| `canali.stato_servizi` | Canale stato servizi esistente |
| `canali.richieste_prodotti` | Canale suggerimenti esistente |
| `canali.recensioni` | Canale pubblico recensioni esistente |
| `canali.log_transcript` | Canale log trascrizioni esistente |
| `canali.ticket` | Canale esistente in cui pubblicare il pannello assistenza |
| `categorie.supporto` | Categoria esistente in cui creare i canali ticket |
| `ruoli.cliente` | Lasciare `0`: viene creato o collegato automaticamente |
| `ruoli.membro` | Lasciare `0`: viene creato o collegato automaticamente |
| `ruoli.staff` | ID dei ruoli staff autorizzati |

Il bot **non rinomina, non modifica la struttura e non elimina** canali o categorie esistenti. I canali ticket vengono creati solo all'apertura di un ticket. Gli ID dei ruoli `Cliente` e `Membro` vengono salvati automaticamente in `config.json` dopo la creazione.

### Accessi da configurare manualmente

- Invita il bot con gli scope `bot` e `applications.commands`.
- Il canale `log_transcript` deve essere visibile ai ruoli staff configurati.
- I canali `catalogo`, `recensioni` e `richieste_prodotti` devono avere i permessi desiderati.
- Il ruolo del bot deve stare sopra ai ruoli `Cliente` e `Membro` nella gerarchia.
- Il bot deve poter creare canali nella categoria supporto.

## Integrazione Shopify

L'integrazione è opzionale: se `shopify.shop_domain` e `shopify.admin_token` sono compilati, il bot può verificare gli ordini nei ticket e importare i prodotti nel catalogo.

### Creare l'app Shopify

1. Shopify Admin → **Impostazioni** → **App e canali di vendita** → **Sviluppa app**
2. Crea un'app personalizzata, ad esempio `DropLab Discord Bot`
3. Configura gli scope **Admin API**:
   - `read_orders`
   - `read_products`
   - `read_all_orders` solo se devi consultare ordini più vecchi di 60 giorni
4. Installa l'app e copia l'**Admin API access token** (`shpat_...`)
5. Inserisci dominio e token in `config.json`

Il token può essere tenuto fuori dal file usando la variabile d'ambiente `SHOPIFY_ADMIN_TOKEN`: se presente, ha priorità sul valore in `config.json`.

### Verifica ordini nei ticket

Quando un cliente apre **Consegna / Info Ordine** e inserisce numero ordine + email:

- se l'ordine esiste e l'email corrisponde, il ticket mostra stato pagamento, evasione, totale, prodotti, tracking e data;
- se l'ordine non viene trovato, l'email non corrisponde o Shopify non risponde, il ticket viene comunque aperto con un avviso per lo staff.

La verifica automatica non blocca mai l'apertura del ticket.

### Importare prodotti

`/importa-prodotto` accetta un ID, un handle o un link Shopify e pubblica nel canale catalogo titolo, descrizione, prezzo, disponibilità, immagine e pulsante di acquisto.

Il bot non gestisce la consegna automatica post-acquisto: per quella servono webhook Shopify e un server pubblico HTTPS.

## Avvio

```bash
python main.py
```

Al primo avvio il bot:

1. carica i dati persistenti;
2. carica i moduli;
3. registra view e modal persistenti in `setup_hook()`;
4. sincronizza i comandi slash sul server;
5. crea o collega i ruoli `Cliente` e `Membro`.

Dopo l'avvio, esegui una volta il comando `/setup-ticket` nel server come amministratore. Il pannello verrà inviato nel canale configurato in `canali.ticket`.

## Comandi

| Comando | Accesso | Funzione |
| --- | --- | --- |
| `/setup-ticket` | Admin | Pubblica il pannello assistenza con i 3 pulsanti |
| `/nuovo-prodotto` | Staff/Admin | Apre il modal per pubblicare un prodotto manualmente |
| `/importa-prodotto` | Staff/Admin | Importa un prodotto da Shopify nel catalogo |
| `/stato-servizi` | Staff/Admin | Crea o aggiorna l'embed di stato servizi |
| `/verifica-cliente` | Staff/Admin | Assegna il ruolo `Cliente` |
| `/store` | Tutti | Mostra lo Store Shopify |
| `/sconto` | Tutti | Mostra il codice sconto configurato |

## Flusso ticket

- **Consegna / Info Ordine**: modal con numero ordine Shopify ed email/prodotto; se Shopify è configurato, l'ordine viene verificato automaticamente prima di mostrare i dettagli nel ticket.
- **Preventivo Custom**: modal con tipo server/prodotto, versione Minecraft e budget.
- **Assistenza Tecnica**: apre direttamente il ticket.
- Il canale viene creato come `ticket-<username>` nella categoria supporto, con accesso esclusivo al cliente, ai due ruoli staff e con `@everyone` bloccato.
- **Prendi in carico** aggiorna il riepilogo con lo staffer assegnato.
- **Chiudi Ticket** genera la trascrizione `.txt`, la invia nel canale log e elimina il canale dopo 5 secondi.
- Se a chiudere è lo staff e non il cliente, viene inviato un DM con il pulsante per lasciare una recensione. Il caso DM bloccati viene gestito con `try/except discord.Forbidden`.
- La recensione viene pubblicata nel canale recensioni con stelle, autore, avatar, prodotto e commento.

## Persistenza

- View e modal usano `custom_id` statici.
- Le view e i modal vengono registrati in `setup_hook()` tramite `bot.add_view()`.
- I ticket attivi sono salvati in `data/store.json`, così i pulsanti continuano a funzionare anche dopo un riavvio.
- Il file `data/store.json` viene creato automaticamente.

## Sicurezza

`config.json` contiene il token del bot e, se configurato, l'Admin API token di Shopify; è escluso da Git tramite `.gitignore`. Non condividere questi token e non pubblicare il file. Se un token viene esposto, rigeneralo dal Discord Developer Portal o dalle credenziali dell'app Shopify. Usa solo gli scope Shopify necessari e, se possibile, mantieni `SHOPIFY_ADMIN_TOKEN` in una variabile d'ambiente.
