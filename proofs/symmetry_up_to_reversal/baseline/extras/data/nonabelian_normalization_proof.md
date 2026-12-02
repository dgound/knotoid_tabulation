# Normalizing the extended homotopy-index triple

Nikonov’s planar setup has \(\pi_1(\bar S,z_0)=F(x,y)\) and the relative path class in \(x\backslash F(x,y)/y\). For a ray-coded path word \(w\) representing the trivial relative class, the reduced word has the form
\[
 w=x^a y^b.
\]
The framed-braid actions described in §3 are: the tail twist \(\tau_0\) left-multiplies the relative path by \(x\) and conjugates based loops by \(x\); the head twist \(\tau_1\) right-multiplies the relative path by \(y\) and acts trivially on based loops; \(\tau_{01}\) acts trivially on both. Thus applying \(\tau_0^{-a}\) and \(\tau_1^{-b}\) sends \(w\) to \(1\) and conjugates every based lobe word together by \(x^{-a}\). It is essential to conjugate the entire polynomial consistently, not normalize each term independently.

Once the relative word is \(1\), a residual pair of endpoint twists would require \(x^m y^n=1\) in the free group. This forces \(m=n=0\), so no nontrivial endpoint-twist stabilizer remains. The normalized based polynomials therefore compare as elements of \(\mathbb Z[F(x,y)]\).

For rotation, write \(\mathrm{rot}=\mathrm{mir}\circ *\) as in Definition 6. Reflection sends each based loop by the order-preserving automorphism \(\psi(x)=x^{-1},\psi(y)=y^{-1}\); crossing switch exchanges early-over and early-under contributions and reverses the crossing sign. In the composition, the two sign reversals cancel, yielding the extended comparison \(\widetilde H_o(\mathrm{rot}K)=\psi(\widetilde H_u(K))\) and \(\widetilde H_u(\mathrm{rot}K)=\psi(\widetilde H_o(K))\). Therefore a mismatch obstructs rotation.

Reference: Igor Nikonov, “Homotopy index polynomials for knotoids,” arXiv:2607.04737v1, §2.6 (Definition 6 and Proposition 4), Definition 7, and §3 (framed-braid actions and Proposition 7). The extension of the ordinary symmetry formula to the full based-word triple follows by applying those diagram operations before quotienting by the framed-braid action.
