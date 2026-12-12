meta:
  id: h16b0_status_reply
  title: H16B0 Floor Lamp 3 observed static status replies
  endian: le
  imports:
    - govee_segment_page
    - speculative/h607c_control
    - speculative/h607c_music_write
doc: |
  Owner-confirmed firmware 1.00.23, advertised Pact 1/3, AES-GCM V2.
  AA01 and AA04 have zero tails in the observed samples. AA05 mode 15
  carries a flag followed by big-endian Kelvin; zero denotes RGB in
  the observed static mode. AA A5 carries 17 logical positions in five
  four-slot pages; the three unused final slots were zero in captures.
  AA07/08 carries a brightness byte and the observed master/pole/base flags.
  AA05 mode 04 carries the little-endian catalogue scene code (22, 10, 15996).
  AA05 mode 13 shares the observed H607C selector/sensitivity layout.
  The remaining music bytes are opaque; no palette upload is qualified.
  Other modes and revisions remain unqualified.
  XOR validation belongs to the runtime envelope.
seq:
  - id: header
    contents: [0xaa]
  - id: domain
    type: u1
    enum: aa_domain
  - id: body
    size: 17
    type:
      switch-on: domain
      cases:
        'aa_domain::power': power_body
        'aa_domain::brightness': brightness_body
        'aa_domain::colormode': colormode_body
        'aa_domain::hw_version': hardware_body
        'aa_domain::segments': govee_segment_page(17, 4, false)
  - id: checksum
    type: u1
enums:
  aa_domain:
    0x01: power
    0x04: brightness
    0x05: colormode
    0x07: hw_version
    0xa5: segments
  color_mode:
    0x04: scene
    0x13: music
    0x15: static
  hardware_selector:
    8: device_info
instances:
  is_device_info:
    value: domain == aa_domain::hw_version and body.as<hardware_body>.selector == hardware_selector::device_info
types:
  hardware_body:
    seq:
      - id: selector
        type: u1
        enum: hardware_selector
      - id: detail
        size-eos: true
        type:
          switch-on: selector
          cases:
            'hardware_selector::device_info': h607c_control::device_info
  power_body:
    seq:
      - id: is_on
        type: u1
        valid:
          any-of: [0, 1]
      - id: unknown_tail
        size-eos: true
  brightness_body:
    seq:
      - id: percent
        type: u1
        valid:
          max: 100
      - id: unknown_tail
        size-eos: true
  colormode_body:
    seq:
      - id: mode
        type: u1
        enum: color_mode
      - id: mode_body
        size: 16
        type:
          switch-on: mode
          cases:
            'color_mode::static': cm_static
            'color_mode::scene': cm_scene
            'color_mode::music': h607c_music_write::music_selector
  cm_scene:
    seq:
      - id: scene_id
        type: u2le
      - id: unknown_tail
        size-eos: true
  cm_static:
    seq:
      - id: unknown_mode_flag
        type: u1
      - id: kelvin
        type: u2be
      - id: unknown_tail
        size-eos: true
