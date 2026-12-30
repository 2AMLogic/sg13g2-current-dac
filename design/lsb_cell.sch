v {xschem version=3.4.7 file_version=1.2}
G {}
K {}
V {}
S {}
E {}
N 200 -360 200 -300 {lab=P}
N 520 -360 520 -300 {lab=M}
N 200 -240 200 -200 {lab=tail}
N 200 -200 360 -200 {lab=tail}
N 360 -200 520 -200 {lab=tail}
N 520 -240 520 -200 {lab=tail}
N 360 -200 360 -160 {lab=tail}
N 360 -100 360 -50 {lab=mid}
N 360 10 360 60 {lab=VSS}
N 90 -270 160 -270 {lab=GP}
N 410 -270 480 -270 {lab=GM}
N 230 -130 320 -130 {lab=VCAS}
N 230 -20 320 -20 {lab=VBIAS}
C {devices/iopin.sym} 200 -360 3 1 {name=p1 lab=P}
C {devices/iopin.sym} 520 -360 3 1 {name=p2 lab=M}
C {devices/ipin.sym} 90 -270 0 0 {name=p3 lab=GP}
C {devices/ipin.sym} 410 -270 0 0 {name=p4 lab=GM}
C {devices/ipin.sym} 230 -20 0 0 {name=p5 lab=VBIAS}
C {devices/ipin.sym} 230 -130 0 0 {name=p6 lab=VCAS}
C {devices/iopin.sym} 360 60 1 1 {name=p7 lab=VSS}
C {sg13g2_pr/sg13_lv_nmos.sym} 340 -20 0 0 {name=MSRC w=10u l=10u ng=1 m=9}
C {sg13g2_pr/sg13_lv_nmos.sym} 340 -130 0 0 {name=MCAS w=2u l=1u ng=1 m=1}
C {sg13g2_pr/sg13_lv_nmos.sym} 180 -270 0 0 {name=MSWP w=1.2u l=0.25u ng=1 m=1}
C {sg13g2_pr/sg13_lv_nmos.sym} 500 -270 0 0 {name=MSWM w=1.2u l=0.25u ng=1 m=1}
C {devices/lab_wire.sym} 200 -200 0 1 {name=l1 lab=tail}
C {devices/lab_wire.sym} 360 -80 0 0 {name=l2 lab=mid}
C {devices/lab_pin.sym} 200 -270 2 0 {name=l3 lab=VSS}
C {devices/lab_pin.sym} 520 -270 2 0 {name=l4 lab=VSS}
C {devices/lab_pin.sym} 360 -130 2 0 {name=l5 lab=VSS}
C {devices/lab_pin.sym} 360 -20 2 0 {name=l6 lab=VSS}
