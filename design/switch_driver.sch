v {xschem version=3.4.7 file_version=1.2}
G {}
K {}
V {}
S {}
E {}
C {devices/ipin.sym} -300 0 0 0 {name=p1 lab=EN}
C {devices/ipin.sym} -300 40 0 0 {name=p2 lab=CK}
C {devices/opin.sym} -300 80 0 0 {name=p3 lab=GP}
C {devices/opin.sym} -300 120 0 0 {name=p4 lab=GM}
C {devices/iopin.sym} -300 160 0 0 {name=p5 lab=VDD}
C {devices/iopin.sym} -300 200 0 0 {name=p6 lab=VSS}
C {sg13g2_pr/sg13_lv_nmos.sym} 0 0 0 0 {name=MCKNN w=0.6u l=0.13u ng=1 m=1 model=sg13_lv_nmos spiceprefix=X}
C {devices/lab_pin.sym} 20 -30 0 1 {name=l1 lab=ckn}
C {devices/lab_pin.sym} -20 0 0 0 {name=l2 lab=CK}
C {devices/lab_pin.sym} 20 30 0 1 {name=l3 lab=VSS}
C {devices/lab_pin.sym} 20 0 0 1 {name=l4 lab=VSS}
C {sg13g2_pr/sg13_lv_pmos.sym} 200 0 0 0 {name=MCKNP w=1.5u l=0.13u ng=1 m=1 model=sg13_lv_pmos spiceprefix=X}
C {devices/lab_pin.sym} 220 30 0 1 {name=l5 lab=ckn}
C {devices/lab_pin.sym} 180 0 0 0 {name=l6 lab=CK}
C {devices/lab_pin.sym} 220 -30 0 1 {name=l7 lab=VDD}
C {devices/lab_pin.sym} 220 0 0 1 {name=l8 lab=VDD}
C {sg13g2_pr/sg13_lv_nmos.sym} 400 0 0 0 {name=MCKPN w=0.6u l=0.13u ng=1 m=1 model=sg13_lv_nmos spiceprefix=X}
C {devices/lab_pin.sym} 420 -30 0 1 {name=l9 lab=ckp}
C {devices/lab_pin.sym} 380 0 0 0 {name=l10 lab=ckn}
C {devices/lab_pin.sym} 420 30 0 1 {name=l11 lab=VSS}
C {devices/lab_pin.sym} 420 0 0 1 {name=l12 lab=VSS}
C {sg13g2_pr/sg13_lv_pmos.sym} 600 0 0 0 {name=MCKPP w=1.5u l=0.13u ng=1 m=1 model=sg13_lv_pmos spiceprefix=X}
C {devices/lab_pin.sym} 620 30 0 1 {name=l13 lab=ckp}
C {devices/lab_pin.sym} 580 0 0 0 {name=l14 lab=ckn}
C {devices/lab_pin.sym} 620 -30 0 1 {name=l15 lab=VDD}
C {devices/lab_pin.sym} 620 0 0 1 {name=l16 lab=VDD}
C {sg13g2_pr/sg13_lv_nmos.sym} 800 0 0 0 {name=MDBN w=0.6u l=0.13u ng=1 m=1 model=sg13_lv_nmos spiceprefix=X}
C {devices/lab_pin.sym} 820 -30 0 1 {name=l17 lab=enb}
C {devices/lab_pin.sym} 780 0 0 0 {name=l18 lab=EN}
C {devices/lab_pin.sym} 820 30 0 1 {name=l19 lab=VSS}
C {devices/lab_pin.sym} 820 0 0 1 {name=l20 lab=VSS}
C {sg13g2_pr/sg13_lv_pmos.sym} 1000 0 0 0 {name=MDBP w=1.5u l=0.13u ng=1 m=1 model=sg13_lv_pmos spiceprefix=X}
C {devices/lab_pin.sym} 1020 30 0 1 {name=l21 lab=enb}
C {devices/lab_pin.sym} 980 0 0 0 {name=l22 lab=EN}
C {devices/lab_pin.sym} 1020 -30 0 1 {name=l23 lab=VDD}
C {devices/lab_pin.sym} 1020 0 0 1 {name=l24 lab=VDD}
C {sg13g2_pr/sg13_lv_nmos.sym} 0 160 0 0 {name=MMDN w=0.6u l=0.13u ng=1 m=1 model=sg13_lv_nmos spiceprefix=X}
C {devices/lab_pin.sym} 20 130 0 1 {name=l25 lab=m}
C {devices/lab_pin.sym} -20 160 0 0 {name=l26 lab=ckn}
C {devices/lab_pin.sym} 20 190 0 1 {name=l27 lab=EN}
C {devices/lab_pin.sym} 20 160 0 1 {name=l28 lab=VSS}
C {sg13g2_pr/sg13_lv_pmos.sym} 200 160 0 0 {name=MMDP w=0.9u l=0.13u ng=1 m=1 model=sg13_lv_pmos spiceprefix=X}
C {devices/lab_pin.sym} 220 190 0 1 {name=l29 lab=m}
C {devices/lab_pin.sym} 180 160 0 0 {name=l30 lab=ckp}
C {devices/lab_pin.sym} 220 130 0 1 {name=l31 lab=EN}
C {devices/lab_pin.sym} 220 160 0 1 {name=l32 lab=VDD}
C {sg13g2_pr/sg13_lv_nmos.sym} 400 160 0 0 {name=MMDBN w=0.6u l=0.13u ng=1 m=1 model=sg13_lv_nmos spiceprefix=X}
C {devices/lab_pin.sym} 420 130 0 1 {name=l33 lab=mb}
C {devices/lab_pin.sym} 380 160 0 0 {name=l34 lab=ckn}
C {devices/lab_pin.sym} 420 190 0 1 {name=l35 lab=enb}
C {devices/lab_pin.sym} 420 160 0 1 {name=l36 lab=VSS}
C {sg13g2_pr/sg13_lv_pmos.sym} 600 160 0 0 {name=MMDBP w=0.9u l=0.13u ng=1 m=1 model=sg13_lv_pmos spiceprefix=X}
C {devices/lab_pin.sym} 620 190 0 1 {name=l37 lab=mb}
C {devices/lab_pin.sym} 580 160 0 0 {name=l38 lab=ckp}
C {devices/lab_pin.sym} 620 130 0 1 {name=l39 lab=enb}
C {devices/lab_pin.sym} 620 160 0 1 {name=l40 lab=VDD}
C {sg13g2_pr/sg13_lv_nmos.sym} 800 160 0 0 {name=MKMN w=0.15u l=0.13u ng=1 m=1 model=sg13_lv_nmos spiceprefix=X}
C {devices/lab_pin.sym} 820 130 0 1 {name=l41 lab=mb}
C {devices/lab_pin.sym} 780 160 0 0 {name=l42 lab=m}
C {devices/lab_pin.sym} 820 190 0 1 {name=l43 lab=VSS}
C {devices/lab_pin.sym} 820 160 0 1 {name=l44 lab=VSS}
C {sg13g2_pr/sg13_lv_pmos.sym} 1000 160 0 0 {name=MKMP w=0.3u l=0.13u ng=1 m=1 model=sg13_lv_pmos spiceprefix=X}
C {devices/lab_pin.sym} 1020 190 0 1 {name=l45 lab=mb}
C {devices/lab_pin.sym} 980 160 0 0 {name=l46 lab=m}
C {devices/lab_pin.sym} 1020 130 0 1 {name=l47 lab=VDD}
C {devices/lab_pin.sym} 1020 160 0 1 {name=l48 lab=VDD}
C {sg13g2_pr/sg13_lv_nmos.sym} 0 320 0 0 {name=MKMBN w=0.15u l=0.13u ng=1 m=1 model=sg13_lv_nmos spiceprefix=X}
C {devices/lab_pin.sym} 20 290 0 1 {name=l49 lab=m}
C {devices/lab_pin.sym} -20 320 0 0 {name=l50 lab=mb}
C {devices/lab_pin.sym} 20 350 0 1 {name=l51 lab=VSS}
C {devices/lab_pin.sym} 20 320 0 1 {name=l52 lab=VSS}
C {sg13g2_pr/sg13_lv_pmos.sym} 200 320 0 0 {name=MKMBP w=0.3u l=0.13u ng=1 m=1 model=sg13_lv_pmos spiceprefix=X}
C {devices/lab_pin.sym} 220 350 0 1 {name=l53 lab=m}
C {devices/lab_pin.sym} 180 320 0 0 {name=l54 lab=mb}
C {devices/lab_pin.sym} 220 290 0 1 {name=l55 lab=VDD}
C {devices/lab_pin.sym} 220 320 0 1 {name=l56 lab=VDD}
C {sg13g2_pr/sg13_lv_nmos.sym} 400 320 0 0 {name=MAN w=0.8u l=0.13u ng=1 m=1 model=sg13_lv_nmos spiceprefix=X}
C {devices/lab_pin.sym} 420 290 0 1 {name=l57 lab=a}
C {devices/lab_pin.sym} 380 320 0 0 {name=l58 lab=mb}
C {devices/lab_pin.sym} 420 350 0 1 {name=l59 lab=VSS}
C {devices/lab_pin.sym} 420 320 0 1 {name=l60 lab=VSS}
C {sg13g2_pr/sg13_lv_pmos.sym} 600 320 0 0 {name=MAP w=2.0u l=0.13u ng=1 m=1 model=sg13_lv_pmos spiceprefix=X}
C {devices/lab_pin.sym} 620 350 0 1 {name=l61 lab=a}
C {devices/lab_pin.sym} 580 320 0 0 {name=l62 lab=mb}
C {devices/lab_pin.sym} 620 290 0 1 {name=l63 lab=VDD}
C {devices/lab_pin.sym} 620 320 0 1 {name=l64 lab=VDD}
C {sg13g2_pr/sg13_lv_nmos.sym} 800 320 0 0 {name=MABN w=0.8u l=0.13u ng=1 m=1 model=sg13_lv_nmos spiceprefix=X}
C {devices/lab_pin.sym} 820 290 0 1 {name=l65 lab=ab}
C {devices/lab_pin.sym} 780 320 0 0 {name=l66 lab=m}
C {devices/lab_pin.sym} 820 350 0 1 {name=l67 lab=VSS}
C {devices/lab_pin.sym} 820 320 0 1 {name=l68 lab=VSS}
C {sg13g2_pr/sg13_lv_pmos.sym} 1000 320 0 0 {name=MABP w=2.0u l=0.13u ng=1 m=1 model=sg13_lv_pmos spiceprefix=X}
C {devices/lab_pin.sym} 1020 350 0 1 {name=l69 lab=ab}
C {devices/lab_pin.sym} 980 320 0 0 {name=l70 lab=m}
C {devices/lab_pin.sym} 1020 290 0 1 {name=l71 lab=VDD}
C {devices/lab_pin.sym} 1020 320 0 1 {name=l72 lab=VDD}
C {sg13g2_pr/sg13_lv_nmos.sym} 0 480 0 0 {name=MSLN w=0.8u l=0.13u ng=1 m=1 model=sg13_lv_nmos spiceprefix=X}
C {devices/lab_pin.sym} 20 450 0 1 {name=l73 lab=s}
C {devices/lab_pin.sym} -20 480 0 0 {name=l74 lab=ckp}
C {devices/lab_pin.sym} 20 510 0 1 {name=l75 lab=a}
C {devices/lab_pin.sym} 20 480 0 1 {name=l76 lab=VSS}
C {sg13g2_pr/sg13_lv_pmos.sym} 200 480 0 0 {name=MSLP w=1.2u l=0.13u ng=1 m=1 model=sg13_lv_pmos spiceprefix=X}
C {devices/lab_pin.sym} 220 510 0 1 {name=l77 lab=s}
C {devices/lab_pin.sym} 180 480 0 0 {name=l78 lab=ckn}
C {devices/lab_pin.sym} 220 450 0 1 {name=l79 lab=a}
C {devices/lab_pin.sym} 220 480 0 1 {name=l80 lab=VDD}
C {sg13g2_pr/sg13_lv_nmos.sym} 400 480 0 0 {name=MSLBN w=0.8u l=0.13u ng=1 m=1 model=sg13_lv_nmos spiceprefix=X}
C {devices/lab_pin.sym} 420 450 0 1 {name=l81 lab=sb}
C {devices/lab_pin.sym} 380 480 0 0 {name=l82 lab=ckp}
C {devices/lab_pin.sym} 420 510 0 1 {name=l83 lab=ab}
C {devices/lab_pin.sym} 420 480 0 1 {name=l84 lab=VSS}
C {sg13g2_pr/sg13_lv_pmos.sym} 600 480 0 0 {name=MSLBP w=1.2u l=0.13u ng=1 m=1 model=sg13_lv_pmos spiceprefix=X}
C {devices/lab_pin.sym} 620 510 0 1 {name=l85 lab=sb}
C {devices/lab_pin.sym} 580 480 0 0 {name=l86 lab=ckn}
C {devices/lab_pin.sym} 620 450 0 1 {name=l87 lab=ab}
C {devices/lab_pin.sym} 620 480 0 1 {name=l88 lab=VDD}
C {sg13g2_pr/sg13_lv_nmos.sym} 800 480 0 0 {name=MKSN w=0.2u l=0.13u ng=1 m=1 model=sg13_lv_nmos spiceprefix=X}
C {devices/lab_pin.sym} 820 450 0 1 {name=l89 lab=sb}
C {devices/lab_pin.sym} 780 480 0 0 {name=l90 lab=s}
C {devices/lab_pin.sym} 820 510 0 1 {name=l91 lab=VSS}
C {devices/lab_pin.sym} 820 480 0 1 {name=l92 lab=VSS}
C {sg13g2_pr/sg13_lv_pmos.sym} 1000 480 0 0 {name=MKSP w=0.4u l=0.13u ng=1 m=1 model=sg13_lv_pmos spiceprefix=X}
C {devices/lab_pin.sym} 1020 510 0 1 {name=l93 lab=sb}
C {devices/lab_pin.sym} 980 480 0 0 {name=l94 lab=s}
C {devices/lab_pin.sym} 1020 450 0 1 {name=l95 lab=VDD}
C {devices/lab_pin.sym} 1020 480 0 1 {name=l96 lab=VDD}
C {sg13g2_pr/sg13_lv_nmos.sym} 0 640 0 0 {name=MKSBN w=0.2u l=0.13u ng=1 m=1 model=sg13_lv_nmos spiceprefix=X}
C {devices/lab_pin.sym} 20 610 0 1 {name=l97 lab=s}
C {devices/lab_pin.sym} -20 640 0 0 {name=l98 lab=sb}
C {devices/lab_pin.sym} 20 670 0 1 {name=l99 lab=VSS}
C {devices/lab_pin.sym} 20 640 0 1 {name=l100 lab=VSS}
C {sg13g2_pr/sg13_lv_pmos.sym} 200 640 0 0 {name=MKSBP w=0.4u l=0.13u ng=1 m=1 model=sg13_lv_pmos spiceprefix=X}
C {devices/lab_pin.sym} 220 670 0 1 {name=l101 lab=s}
C {devices/lab_pin.sym} 180 640 0 0 {name=l102 lab=sb}
C {devices/lab_pin.sym} 220 610 0 1 {name=l103 lab=VDD}
C {devices/lab_pin.sym} 220 640 0 1 {name=l104 lab=VDD}
C {sg13g2_pr/sg13_lv_nmos.sym} 400 640 0 0 {name=MP1N w=1.5u l=0.13u ng=1 m=1 model=sg13_lv_nmos spiceprefix=X}
C {devices/lab_pin.sym} 420 610 0 1 {name=l105 lab=p1}
C {devices/lab_pin.sym} 380 640 0 0 {name=l106 lab=s}
C {devices/lab_pin.sym} 420 670 0 1 {name=l107 lab=VSS}
C {devices/lab_pin.sym} 420 640 0 1 {name=l108 lab=VSS}
C {sg13g2_pr/sg13_lv_pmos.sym} 600 640 0 0 {name=MP1P w=3.6u l=0.13u ng=1 m=1 model=sg13_lv_pmos spiceprefix=X}
C {devices/lab_pin.sym} 620 670 0 1 {name=l109 lab=p1}
C {devices/lab_pin.sym} 580 640 0 0 {name=l110 lab=s}
C {devices/lab_pin.sym} 620 610 0 1 {name=l111 lab=VDD}
C {devices/lab_pin.sym} 620 640 0 1 {name=l112 lab=VDD}
C {sg13g2_pr/sg13_lv_nmos.sym} 800 640 0 0 {name=MP2N w=6u l=0.13u ng=1 m=1 model=sg13_lv_nmos spiceprefix=X}
C {devices/lab_pin.sym} 820 610 0 1 {name=l113 lab=GP}
C {devices/lab_pin.sym} 780 640 0 0 {name=l114 lab=p1}
C {devices/lab_pin.sym} 820 670 0 1 {name=l115 lab=VSS}
C {devices/lab_pin.sym} 820 640 0 1 {name=l116 lab=VSS}
C {sg13g2_pr/sg13_lv_pmos.sym} 1000 640 0 0 {name=MP2P w=7.5u l=0.13u ng=1 m=2 model=sg13_lv_pmos spiceprefix=X}
C {devices/lab_pin.sym} 1020 670 0 1 {name=l117 lab=GP}
C {devices/lab_pin.sym} 980 640 0 0 {name=l118 lab=p1}
C {devices/lab_pin.sym} 1020 610 0 1 {name=l119 lab=VDD}
C {devices/lab_pin.sym} 1020 640 0 1 {name=l120 lab=VDD}
C {sg13g2_pr/sg13_lv_nmos.sym} 0 800 0 0 {name=MN1N w=1.5u l=0.13u ng=1 m=1 model=sg13_lv_nmos spiceprefix=X}
C {devices/lab_pin.sym} 20 770 0 1 {name=l121 lab=n1}
C {devices/lab_pin.sym} -20 800 0 0 {name=l122 lab=sb}
C {devices/lab_pin.sym} 20 830 0 1 {name=l123 lab=VSS}
C {devices/lab_pin.sym} 20 800 0 1 {name=l124 lab=VSS}
C {sg13g2_pr/sg13_lv_pmos.sym} 200 800 0 0 {name=MN1P w=3.6u l=0.13u ng=1 m=1 model=sg13_lv_pmos spiceprefix=X}
C {devices/lab_pin.sym} 220 830 0 1 {name=l125 lab=n1}
C {devices/lab_pin.sym} 180 800 0 0 {name=l126 lab=sb}
C {devices/lab_pin.sym} 220 770 0 1 {name=l127 lab=VDD}
C {devices/lab_pin.sym} 220 800 0 1 {name=l128 lab=VDD}
C {sg13g2_pr/sg13_lv_nmos.sym} 400 800 0 0 {name=MN2N w=6u l=0.13u ng=1 m=1 model=sg13_lv_nmos spiceprefix=X}
C {devices/lab_pin.sym} 420 770 0 1 {name=l129 lab=GM}
C {devices/lab_pin.sym} 380 800 0 0 {name=l130 lab=n1}
C {devices/lab_pin.sym} 420 830 0 1 {name=l131 lab=VSS}
C {devices/lab_pin.sym} 420 800 0 1 {name=l132 lab=VSS}
C {sg13g2_pr/sg13_lv_pmos.sym} 600 800 0 0 {name=MN2P w=7.5u l=0.13u ng=1 m=2 model=sg13_lv_pmos spiceprefix=X}
C {devices/lab_pin.sym} 620 830 0 1 {name=l133 lab=GM}
C {devices/lab_pin.sym} 580 800 0 0 {name=l134 lab=n1}
C {devices/lab_pin.sym} 620 770 0 1 {name=l135 lab=VDD}
C {devices/lab_pin.sym} 620 800 0 1 {name=l136 lab=VDD}
