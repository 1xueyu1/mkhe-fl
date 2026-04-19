package mkrlwe

import "github.com/ldsec/lattigo/v2/ring"
import "github.com/ldsec/lattigo/v2/rlwe"
import "github.com/ldsec/lattigo/v2/utils"

// decryptor is a structure used to decrypt ciphertext. It stores the secret-key.
type Decryptor struct {
	params Parameters
	ringQ  *ring.Ring
	pool   *ring.Poly
	sk     *SecretKey
}

// NewDecryptor instantiates a new generic RLWE Decryptor.
func NewDecryptor(params Parameters) *Decryptor {

	return &Decryptor{
		params: params,
		ringQ:  params.RingQ(),
		pool:   params.RingQ().NewPoly(),
	}
}

// PartialDecrypt partially decrypts the ct with single secretkey sk and update result inplace
func (decryptor *Decryptor) PartialDecrypt(ct *Ciphertext, sk *SecretKey) {
	if ct == nil || sk == nil {
		return
	}

	ringQ := decryptor.ringQ
	id := sk.ID
	component, hasComponent := ct.Value[id]
	if !hasComponent || component == nil {
		// No-op when this secret-key component is not present in the ciphertext.
		return
	}
	level := ct.Level()

	if !component.IsNTT {
		ringQ.NTTLvl(level, component, component)
	}

	ringQ.MulCoeffsMontgomeryLvl(level, component, sk.Value.Q, component)

	if !component.IsNTT {
		ringQ.InvNTTLvl(level, component, component)
	}

	if ct.Value["0"] == nil {
		ct.Value["0"] = ringQ.NewPoly()
	}

	ringQ.AddLvl(level, ct.Value["0"], component, ct.Value["0"])
	delete(ct.Value, id)
}

// Decrypt decrypts the ciphertext with given secretkey set and write the result in ptOut.
// The level of the output plaintext is min(ciphertext.Level(), plaintext.Level())
// Output domain will match plaintext.Value.IsNTT value.
func (decryptor *Decryptor) Decrypt(ciphertext *Ciphertext, skSet *SecretKeySet, plaintext *rlwe.Plaintext) {
	ringQ := decryptor.ringQ
	level := utils.MinInt(ciphertext.Level(), plaintext.Level())
	plaintext.Value.Coeffs = plaintext.Value.Coeffs[:level+1]

	ctTmp := ciphertext.CopyNew()
	idset := ctTmp.IDSet()
	for _, sk := range skSet.Value {
		if idset.Has(sk.ID) {
			decryptor.PartialDecrypt(ctTmp, sk)
		}
	}

	if len(ctTmp.Value) > 1 {
		panic("Cannot Decrypt: there is a missing secretkey")
	}

	ringQ.ReduceLvl(level, ctTmp.Value["0"], plaintext.Value)
}
