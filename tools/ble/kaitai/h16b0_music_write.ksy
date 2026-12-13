meta:
  id: h16b0_music_write
  title: H16B0 Floor Lamp 3 observed music selector
  endian: le
doc: |
  Owner-confirmed firmware 1.00.23, Pact 1/3, encrypted V2.
  Thirteen mode IDs observed in app readback and qualified through
  selector-only activation from static blue. No companion upload.
  0x82 is readback-only (app Custom; legacy slug paired retained).
  The remaining status bytes are opaque and may differ from app defaults.
  Writes use a zero tail; profile admission gates sensitivity and modes.
seq:
  - id: header
    contents: [0x33, 0x05, 0x13]
  - id: selector
    size: 16
    type: music_selector
  - id: checksum
    type: u1
enums:
  music_mode:
    51: hopping
    79: fusion
    80: torch
    81: luminous
    114: rhythm
    115: touching
    116: fantasy
    130: paired
    131: stippling
    132: splash
    133: spring
    134: bounce
    135: spray
    137: separation
types:
  music_selector:
    seq:
      - id: mode_id
        type: u1
        enum: music_mode
      - id: sensitivity
        type: u1
      - id: unknown_tail
        size-eos: true
    instances:
      is_legacy:
        value: false
