# galivelop-shared-dealer

**GVSDealer** (Galivelop Share Dealer): coordinación entre repos. Cuando un repo necesita algo de otro, se lo pide
por GVSDealer, que guarda el mensaje, lo hace llegar al destino y sigue su estado hasta cerrarlo. En diseño: ver
[`docs/design/ddd.md`](docs/design/ddd.md); esquemas y núcleo de H1 en
[`docs/design/h1-nucleo.md`](docs/design/h1-nucleo.md).

## Desarrollo

- Paquete `gvsd` (núcleo puro: esquemas, ids, estado de los mensajes y Buzón): Python ≥3.10, sin dependencias.
- Tests: `python3 -B -m unittest discover -s tests -t .`

## Licencia

- Código: [MIT](LICENSE).
- Contenido (documentos, datos, textos): [CC BY-NC-SA 4.0](LICENSE-content.md).
- Material de terceros, con su propia licencia: [THIRD-PARTY.md](THIRD-PARTY.md).
