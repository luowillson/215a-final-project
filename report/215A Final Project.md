## Specs 
```
Gain = 4
Differential Output Swing = 1.6 Vpp
Gain Error < 2%
C_l = 3 pF
Supply Voltage = 1.8 V
```
*Minimize large signal settling time to 1% accuracy with 8 mW power budget*
![[Pasted image 20261119212647.png]]
## Design equations 
`Beta = Cf/(Cf + Cs + Cin)`
`Cin = Cgg1 + Cgd1 * gm1/gm3`

`tau = C load total / (Beta * kappa * gm)`
`C load total = Cl + (1-Beta)Cf`
`Kappa = gm3/(gm3 + gds5 + gds1)`

`RR0 = Beta * kappa * gm1(Ro_up||Ro_down)`
`Ro_up = (1 + gm3/gds3)(1/(gds5+gds1))`
`Ro_down = (1 + gm7/gds7)(1/gds9)`

## Design constraints 
Gain error 2%
`Open loop gain = 245 (48 dB)`
Choose more conservative value 
`Open loop gain = 52 dB`

800 mV swing for single branch 
choose *`gm/Id = 9`*
890 mV Vdsat 

Choose `Vds9 and Vds5 = 0.3 V`
Sit well above saturation 
Then `Vds3 and Vds7 = 0.6 V`

## Choices 
Input pair: gm/Id = 16 and L = 0.18 um 
Others: gm/Id = 9 L_n = 0.35 L_p = 0.40
Cf = 0.5 pF
Cs = 2 pF

## Results 
- Final settling value: 789.1 mV and -789.305 mV
- Total resistance 99.91 kΩ
- 