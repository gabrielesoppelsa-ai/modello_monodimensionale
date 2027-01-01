# Modello monodimensionale

Programma didattico e professionale in sviluppo per il calcolo idrodinamico fluviale monodimensionale. Calcola la geometria bagnata di sezioni trasversali descritte da 3 a 10 punti, la portata in moto uniforme con scabrezza differenziata secondo Einstein–Banks e profili di moto permanente variato subcritici e supercritici con il metodo Standard Step.

## Avvio della maschera interattiva

Requisito: **Python 3.9 o successivo**. Non sono necessari pacchetti esterni.

Dalla cartella del repository esegui:

```bash
python3 maschera.py
```

Su Windows, se il comando `python3` non è disponibile, usa:

```bat
py maschera.py
```

Si apre automaticamente il browser all'indirizzo locale `http://127.0.0.1:8765/`. Se non si apre, copia quell'indirizzo nella barra del browser. La maschera è accessibile **solo dal computer locale**: il server è vincolato a `127.0.0.1` e non viene esposto in rete.

Nella maschera:

1. scegli nel menu **Tipo di calcolo** la verifica di una sezione a moto uniforme, il moto permanente variato in canale prismatico oppure quello con sezioni variabili; per un profilo scegli anche il **Regime del profilo** subcritico o supercritico;
2. per la sezione singola, scrivi un punto per riga nel formato `x, z`, usando il punto per i decimali; per le sezioni variabili compila invece le schede generate dal numero di sezioni inserito;
3. inserisci da 3 a 10 punti ordinati da sinistra a destra, con ascisse non decrescenti e quote `z` assolute in **m s.l.m.**;
4. inserisci la quota del pelo libero `H` in m s.l.m.;
5. scegli il sistema di scabrezza **Gauckler–Strickler `K_s`** (predefinito) oppure **Manning `n`** e inserisci un coefficiente per ogni segmento, nello stesso ordine; cambiando sistema, i valori vengono convertiti automaticamente e il loro numero deve essere pari al numero di punti meno uno;
6. per il moto uniforme inserisci la **pendenza del tratto `i₀`** in m/m, che in questo calcolo coincide con la cadente di attrito `S_f`, e premi **Calcola sezione**; per il moto variato compila i dati del profilo e premi **Calcola profilo**.

I coefficienti di scabrezza, la cadente e gli altri valori iniziali sono **valori didattici modificabili**, non valori impostati per un caso reale.

## Esempio didattico: sezione e moto uniforme

Punti della sezione:

```text
-5.5, 3.0
0.0, 0.0
5.5, 0.0
9.5, 3.0
```

Valori iniziali:

```text
H = 2.5 m s.l.m.
K_s = 28.57142857142857, 40, 28.57142857142857 m^(1/3)/s
n corrispondenti = 0.035, 0.025, 0.035 s/m^(1/3)
i₀ = S_f = 0.0005 m/m
```

Con questi dati la maschera deve mostrare:

```text
A = 23.645833 m²
P = 14.887485 m
R = 1.588303 m
T = 13.416667 m
K_s equivalente = 31.570140828 m^(1/3)/s
n equivalente = 0.031675500 s/m^(1/3)
Q = 22.723314 m³/s
V = 0.960986 m/s
```

La portata è calcolata con le formule di Manning e Gauckler–Strickler:

```text
K_s = 1/n
n_i = 1/K_s,i                         se l'input è Strickler
n_eq = sqrt(sum(P_i * n_i²) / P)     Einstein–Banks
K_s,eq = 1/n_eq
Q = K_s,eq * A * R^(2/3) * sqrt(S_f) = (A / n_eq) * R^(2/3) * sqrt(S_f)
V = Q / A
```

La conversione in `n_i` viene fatta prima di Einstein–Banks; non si calcola una media diretta dei coefficienti `K_s`.

Le porzioni asciutte hanno perimetro bagnato nullo e non contribuiscono a `n_eq`. Se l'intera sezione è asciutta, la maschera mostra `Q = 0` e `V = 0`.

## Profilo subcritico di rigurgito

Il menu **Tipo di calcolo** separa la verifica a moto uniforme dalle due modalità di moto permanente variato: **canale prismatico** e **sezioni variabili lungo il canale**. In entrambe le modalità di profilo, le progressive di calcolo crescono **da valle verso monte** e il livello assegnato a valle è la condizione al contorno.

La rappresentazione segue la convenzione richiesta: **da monte a valle, da sinistra a destra**. La tabella parte dalla sezione di monte e termina a valle; nel disegno monte è a sinistra, valle a destra e una freccia indica il senso del moto da sinistra a destra. Questa convenzione grafica non modifica l'ordine di calcolo Standard Step né i risultati.

### Canale prismatico

La sezione e i coefficienti di scabrezza selezionati sopra restano gli stessi in tutto il canale e vengono traslati verticalmente secondo la pendenza del fondo.

Valori iniziali modificabili:

```text
Q = 10 m³/s
H a valle = 2.5 m s.l.m.
Lunghezza = 1000 m
Numero di tratti = 20
Pendenza del fondo i₀ = 0.0005 m/m
alpha = 1.0
```

Per ogni tratto il metodo Standard Step risolve:

```text
E_monte - E_valle = dx * (S_f,valle + S_f,monte) / 2
E = quota pelo libero + alpha * V² / (2 g)
S_f = (Q / K)²
```

La scabrezza equivalente e la cadente di attrito sono ricalcolate a ogni livello. Con i valori iniziali, i risultati agli estremi devono essere:

```text
Progressiva     1000 m    0 m
Fondo           0.500000  0.000000 m
Pelo libero     2.627761  2.500000 m
Profondità      2.127761  2.500000 m
Froude          0.136247  0.101708
S_f             0.000175958  0.000096833
K_s_eq          31.937809092  31.570140828 m^(1/3)/s
```

### Sezioni variabili lungo il canale

Nella modalità **Sezioni variabili** il campo **Numero di sezioni** genera una scheda per ogni sezione. Ogni scheda contiene la progressiva, le righe dei punti `x,z` e i coefficienti di scabrezza; si possono aggiungere o eliminare punti con i pulsanti della scheda. Servono da 2 a 101 sezioni, da 3 a 10 punti per sezione e un coefficiente per ogni segmento. Le ascisse `x` sono in metri e le quote `z` sono **assolute in m s.l.m.**; il livello assegnato a valle si applica alla progressiva minima. Le schede possono essere compilate in qualsiasi ordine e vengono riordinate automaticamente per il calcolo. Il selettore Gauckler–Strickler / Manning e la conversione automatica valgono anche per queste schede.

Ogni scheda include un’**anteprima geometrica** della sezione, con assi, punti e quote, aggiornata mentre si modificano progressive e coordinate. Se i dati sono incompleti o non validi, l’avviso compare nella sola scheda interessata. Le anteprime in input mostrano soltanto la geometria inserita, non il pelo libero calcolato.

### Importazione da file TXT o CSV

Con **Importa sezioni da file TXT o CSV** si possono caricare tutte le sezioni in una sola operazione. Il file, di dimensione massima **1 MiB**, viene letto localmente dal browser e non viene inviato a servizi remoti. L’importazione è **tutte o niente**: se il file non è valido, le schede precedenti restano invariate e viene mostrato l’errore. Dopo un import riuscito bisogna controllare le schede e premere **Calcola profilo**.

Il file **TXT** usa una sezione per riga, nel formato già supportato dalle API:

```text
progressiva | x,z; x,z; … | coefficienti di scabrezza
```

Il file **CSV** usa il separatore `;`, il punto per i decimali e questa intestazione esatta:

```text
progressiva_m;punto;x_m;z_m_slm;coefficiente_tratto_successivo
```

Contiene una riga per ogni punto. Il coefficiente si riferisce al tratto che inizia in quel punto; nell’ultimo punto di ciascuna sezione la relativa cella deve essere vuota. I numeri dei punti devono essere consecutivi a partire da 1. Le quote `z_m_slm` sono assolute in **m s.l.m.** e il sistema di scabrezza selezionato nella maschera si applica a tutti i coefficienti importati. Esempio di una sezione con quattro punti:

```text
1000;1;-5.0;3.5;30
1000;2;0.0;0.5;35
1000;3;5.0;0.5;30
1000;4;8.5;3.5;
```

Dalla maschera si possono scaricare **esempio-sezioni.csv** ed **esempio-sezioni.txt**, che contengono le stesse tre sezioni iniziali e usano coefficienti Gauckler–Strickler. Per importarli senza convertirli, lascia selezionato **Gauckler–Strickler**.

Per compatibilità con le API precedenti, le schede sono serializzate nel formato:

```text
progressiva | x,z; x,z; … | coefficienti di scabrezza
```

I valori iniziali delle tre schede sono equivalenti a:

```text
1000 | -5.0,3.5; 0.0,0.5; 5.0,0.5; 8.5,3.5 | 30,35,30
500 | -5.5,3.25; 0.0,0.25; 5.5,0.25; 9.5,3.25 | 28.57142857142857,40,28.57142857142857
0 | -5.5,3.0; 0.0,0.0; 5.5,0.0; 9.5,3.0 | 28.57142857142857,40,28.57142857142857
```

Con `Q = 10 m³/s`, livello a valle `2.5 m s.l.m.` e `alpha = 1`, i risultati attesi, già ordinati da monte a valle, sono:

```text
Progressiva     1000 m    500 m     0 m
Fondo           0.500000  0.250000  0.000000 m
Pelo libero     2.636525  2.554641  2.500000 m
Profondità      2.136525  2.304641  2.500000 m
Froude          0.149467  0.117970  0.101708
K_s_eq          31.740644652  31.752449205  31.570140828
```

L'errore massimo sul bilancio dell'energia è inferiore a `3e-08 m`.

Il disegno longitudinale usa **scale orizzontale e verticale diverse**. La tabella e il disegno si aggiornano con **Calcola profilo**.

## Profilo supercritico

Seleziona **Regime del profilo → Supercritico – condizione a monte** e assegna la **quota del pelo libero a monte**. Il calcolo parte dalla progressiva massima e procede **da monte verso valle**; tabella e disegno restano invece rappresentati da monte a valle, da sinistra a destra. La modalità è disponibile sia per il canale prismatico sia per le sezioni variabili.

Per ogni tratto vale lo stesso bilancio dell'energia:

```text
E_monte - E_valle = dx * (S_f,monte + S_f,valle) / 2
E = quota pelo libero + alpha * V² / (2 g)
```

In ogni sezione deve risultare `alpha * Fr² > 1`. Se serve passare attraverso il flusso critico o un **risalto idraulico**, il programma si interrompe con un errore invece di forzare una soluzione.

Esempio didattico con la sezione e i coefficienti iniziali del canale prismatico:

```text
Q = 10 m³/s
H a monte = 25.5 m s.l.m.
Lunghezza = 1000 m
Numero di tratti = 20
Pendenza del fondo i₀ = 0.025 m/m
alpha = 1.0
```

Risultati attesi agli estremi, ordinati da monte a valle:

```text
Progressiva     1000 m    0 m
Fondo           25.000000 0.000000 m
Pelo libero     25.500000 0.496825 m
Profondità      0.500000  0.496825 m
Froude          1.522933  1.538307
```

L'errore massimo sul bilancio dell'energia è inferiore a `1.5e-08 m`.

Limiti comuni alle due modalità e ai due regimi:

- è richiesto un unico livello critico nella sezione;
- non sono incluse perdite localizzate, opere idrauliche ed esondazioni;
- il subcritico rifiuta una condizione critica o supercritica; il supercritico rifiuta una condizione critica o subcritica e ogni soluzione che richieda un risalto;
- se il pelo libero supera la sommità, il programma si interrompe con un messaggio invece di forzare una soluzione;
- per le sezioni variabili il calcolo è effettuato soltanto nelle sezioni inserite, senza interpolazioni aggiuntive.

Per usare un'altra porta o evitare l'apertura automatica del browser:

```bash
python3 maschera.py --port 8766 --no-browser
```

Premi **Ctrl+C** nel terminale per chiudere l'applicazione.

## Relazioni DOCX e PDF

Dopo un calcolo del profilo riuscito, premi **Scarica relazione DOCX** oppure **Scarica relazione PDF**. Il browser scarica `relazione-profilo.docx` o `relazione-profilo.pdf` nella cartella Download; entrambi i file si riferiscono all'ultimo profilo calcolato correttamente, anche se nel frattempo sono stati modificati i campi senza ricalcolare.

Le relazioni contengono i dati generali, il regime e la direzione di calcolo, le geometrie e i coefficienti inseriti, la tabella dei risultati ordinata da monte a valle, il metodo Standard Step e i limiti del modello. Il PDF è impaginato in formato A4 orizzontale su più pagine, con intestazioni ripetute e numerazione delle pagine.

La sezione **5. Disegni idraulici** contiene:

- un disegno per ogni sezione calcolata, ordinato da monte a valle, con contorno, pelo libero `H` e freccia della profondità **`H-z_fondo`** in metri;
- il profilo longitudinale di fondo e pelo libero, con tracce verticali delle sezioni, **monte a sinistra**, **valle a destra** e freccia del moto da sinistra a destra;
- schemi delle tracce con la progressiva di ogni sezione, ripartiti in gruppi di massimo 8 per mantenere leggibili le etichette.

Nel DOCX le figure sono PNG generati localmente e incorporati nel file; nel PDF sono disegnate in forma vettoriale. Le quote nei disegni usano tre cifre decimali.

Nelle stampe DOCX e PDF la portata, le coordinate, le distanze, le progressive, le quote e le velocità sono riportate con **tre cifre decimali**. Le tabelle indicano l'unità di misura di ogni grandezza; per le grandezze adimensionali, come Froude, pendenze, coefficiente di energia e numero di tratti, è indicata la scritta **adim.**. I coefficienti di scabrezza conservano le cifre decimali necessarie per non perdere precisione.

I file vengono generati localmente, senza servizi remoti e senza pacchetti esterni.

## Test

```bash
python3 -m unittest discover -v
```

La maschera usa `geometry.py` per la geometria, `roughness.py` per scabrezza e portata, `backwater.py` per i profili Standard Step, `drawings.py` per le figure condivise, `report.py` per il contenuto e le relazioni DOCX e `pdf_report.py` per le relazioni PDF. I test comprendono moto uniforme, profili M1 e M2, sezioni prismatiche e variabili, conversione Manning/Strickler, bilancio dell'energia, input non validi, flusso supercritico, esondazione, orientamento e quote dei disegni, PNG e verifica strutturale di DOCX e PDF.
