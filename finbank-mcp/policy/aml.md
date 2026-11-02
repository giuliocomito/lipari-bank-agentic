# Policy antiriciclaggio del LipariBank — versione 1.0 (bootcamp)

Regolamento interno del LipariBank del bootcamp, ispirato agli obblighi del
D.Lgs. 231/2007 ma semplificato per il corso: è materiale didattico. Si cita per
articolo: «Policy AML, art. 2».

## Art. 1 — Soglia di audit rafforzato
Un'operazione di importo superiore a 5.000,00 EUR è registrata nell'audit rafforzato,
con chi l'ha disposta, il correlation id, l'importo e l'istante di esecuzione.

## Art. 2 — Soglia di verifica
Un'operazione di importo superiore a 10.000,00 EUR è segnalata per verifica prima
dell'esecuzione e non viene eseguita finché la verifica non è chiusa.

## Art. 3 — Frazionamento
Più operazioni sotto soglia verso la stessa controparte nello stesso giorno si valutano
insieme: se la somma supera una soglia, valgono gli articoli 1 e 2.

## Art. 4 — Audit trail
Le registrazioni degli articoli 1 e 2 sono persistite nel database: un log applicativo
non basta.
