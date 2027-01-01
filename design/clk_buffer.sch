v {xschem version=3.4.7 file_version=1.2}
G {}
K {}
V {}
S {}
E {}
C {devices/ipin.sym} -300 0 0 0 {name=p1 lab=CLK}
C {devices/opin.sym} -300 40 0 0 {name=p2 lab=CK}
C {devices/iopin.sym} -300 80 0 0 {name=p3 lab=VDD}
C {devices/iopin.sym} -300 120 0 0 {name=p4 lab=VSS}
C {sg13g2_pr/sg13_lv_nmos.sym} 0 0 0 0 {name=M1N w=8u l=0.13u ng=1 m=3 model=sg13_lv_nmos spiceprefix=X}
C {devices/lab_pin.sym} 20 -30 0 1 {name=l1 lab=ckn}
C {devices/lab_pin.sym} -20 0 0 0 {name=l2 lab=CLK}
C {devices/lab_pin.sym} 20 30 0 1 {name=l3 lab=VSS}
C {devices/lab_pin.sym} 20 0 0 1 {name=l4 lab=VSS}
C {sg13g2_pr/sg13_lv_pmos.sym} 200 0 0 0 {name=M1P w=8u l=0.13u ng=1 m=3 model=sg13_lv_pmos spiceprefix=X}
C {devices/lab_pin.sym} 220 30 0 1 {name=l5 lab=ckn}
C {devices/lab_pin.sym} 180 0 0 0 {name=l6 lab=CLK}
C {devices/lab_pin.sym} 220 -30 0 1 {name=l7 lab=VDD}
C {devices/lab_pin.sym} 220 0 0 1 {name=l8 lab=VDD}
C {sg13g2_pr/sg13_lv_nmos.sym} 400 0 0 0 {name=M2N w=8u l=0.13u ng=1 m=8 model=sg13_lv_nmos spiceprefix=X}
C {devices/lab_pin.sym} 420 -30 0 1 {name=l9 lab=CK}
C {devices/lab_pin.sym} 380 0 0 0 {name=l10 lab=ckn}
C {devices/lab_pin.sym} 420 30 0 1 {name=l11 lab=VSS}
C {devices/lab_pin.sym} 420 0 0 1 {name=l12 lab=VSS}
C {sg13g2_pr/sg13_lv_pmos.sym} 600 0 0 0 {name=M2P w=10u l=0.13u ng=1 m=24 model=sg13_lv_pmos spiceprefix=X}
C {devices/lab_pin.sym} 620 30 0 1 {name=l13 lab=CK}
C {devices/lab_pin.sym} 580 0 0 0 {name=l14 lab=ckn}
C {devices/lab_pin.sym} 620 -30 0 1 {name=l15 lab=VDD}
C {devices/lab_pin.sym} 620 0 0 1 {name=l16 lab=VDD}
