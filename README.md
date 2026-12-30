# Modello monodimensionale

Programma didattico e professionale in sviluppo per il calcolo idrodinamico fluviale monodimensionale. Il primo step calcola la geometria bagnata di sezioni trasversali descritte da 3 a 10 punti.

## Avvio della maschera interattiva

Requisito: **Python 3.9 o successivo**. Non sono necessari pacchetti esterni.

Dalla cartella del repository esegui:

```bash
python3 maschera.py
```

Su Windows, se il comando `python3` non è disponibile, prova:

```bat
py maschera.py
```

Si apre automaticamente il browser all'indirizzo locale `http://127.0.0.1:8765/`. Se non si apre, copia quell'indirizzo nella barra del browser. La maschera è accessibile **solo dal computer locale**: il server è vincolato a `127.0.0.1` e non viene esposto in rete.

Nella maschera:

1. scrivi un punto per riga nel formato `x, z`, usando il punto per i decimali;
2. inserisci da 3 a 10 punti ordinati da sinistra a destra, con ascisse non decrescenti;
3. inserisci la quota del pelo libero `H` in metri;
4. premi **Calcola** per vedere il disegno e i risultati geometrici.

Esempio:

```text
-5.5, 3.0
0.0, 0.0
5.5, 0.0
9.5, 3.0
```

Con `H = 2.0`, questo esempio produce un'area bagnata di `17.333333 m²`.

Per usare un'altra porta o evitare l'apertura automatica del browser:

```bash
python3 maschera.py --port 8766 --no-browser
```

Premi **Ctrl+C** nel terminale per chiudere l'applicazione.

## Test

```bash
python3 -m unittest discover -v
```

La maschera usa esclusivamente `geometry.py` per i calcoli. Non calcola ancora la portata: questo arriverà con i passi successivi.
