# Modello monodimensionale

Programma didattico e professionale in sviluppo per il calcolo idrodinamico fluviale monodimensionale. Calcola la geometria bagnata di sezioni trasversali descritte da 3 a 10 punti e la portata in moto uniforme con scabrezza differenziata secondo Einstein–Banks.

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

1. scrivi un punto per riga nel formato `x, z`, usando il punto per i decimali;
2. inserisci da 3 a 10 punti ordinati da sinistra a destra, con ascisse non decrescenti;
3. inserisci la quota del pelo libero `H` in metri;
4. inserisci un coefficiente di Manning `n` per ogni segmento tra punti consecutivi, nello stesso ordine; il numero di coefficienti deve essere pari al numero di punti meno uno;
5. inserisci la cadente di attrito `S_f` in m/m; per il moto uniforme può essere assunta uguale alla pendenza del fondo;
6. premi **Calcola** per vedere il disegno, i risultati geometrici e la portata.

I coefficienti `n` e la cadente iniziali sono **valori didattici modificabili**, non valori impostati per un caso reale.

## Esempio didattico

Punti della sezione:

```text
-5.5, 3.0
0.0, 0.0
5.5, 0.0
9.5, 3.0
```

Valori iniziali:

```text
H = 2.5 m
n = 0.035, 0.025, 0.035
S_f = 0.0005 m/m
```

Con questi dati la maschera deve mostrare:

```text
A = 23.645833 m²
P = 14.887485 m
R = 1.588303 m
T = 13.416667 m
n equivalente = 0.031675500
Q = 22.723314 m³/s
V = 0.960986 m/s
```

La portata è calcolata con la formula di Manning:

```text
n_eq = sqrt(sum(P_i * n_i²) / P)
Q = (A / n_eq) * R^(2/3) * sqrt(S_f)
V = Q / A
```

Le porzioni asciutte hanno perimetro bagnato nullo e non contribuiscono a `n_eq`. Se l'intera sezione è asciutta, la maschera mostra `Q = 0` e `V = 0`.

Per usare un'altra porta o evitare l'apertura automatica del browser:

```bash
python3 maschera.py --port 8766 --no-browser
```

Premi **Ctrl+C** nel terminale per chiudere l'applicazione.

## Test

```bash
python3 -m unittest discover -v
```

La maschera usa `geometry.py` per la geometria e `roughness.py` per scabrezza e portata. Non calcola ancora i profili di rigurgito in moto permanentemente variato.
