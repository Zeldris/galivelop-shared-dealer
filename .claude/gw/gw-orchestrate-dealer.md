# gw-orchestrate-dealer — notas del proyecto

- **Tamaño de un encargo:** uno que toca más de un módulo o se estima en más de unas 50 llamadas se parte; cada parte
  pasa sus tests y la sesión revisa su diff. Motivo: `CTR-3 A` (lector del Canal, fixtures y tests en uno) hizo 122
  llamadas con 94k de contexto medio, 11,4 M de entrada; los encargos de 26 a 53 llamadas se quedaron en 40-53k
  (retro v0.6, G1, Q-116).
