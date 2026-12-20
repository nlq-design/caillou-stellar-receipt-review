#![no_std]

use soroban_sdk::{contract, contracterror, contractimpl, contracttype, Address, BytesN, Env};

/// Domain-separated reference hash, keyed separately from the evidence digest.
#[contracttype]
#[derive(Clone)]
enum Key {
    Publisher,
    Receipt(BytesN<32>),
}

#[contracterror]
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
#[repr(u32)]
pub enum Error {
    AlreadyRecorded = 1,
    EmptyReference = 2,
    EmptyDigest = 3,
}

#[contract]
pub struct Registry;

#[contractimpl]
impl Registry {
    /// Initial publisher must be a dedicated demo account, never a personal wallet.
    pub fn __constructor(env: Env, publisher: Address) {
        env.storage().instance().set(&Key::Publisher, &publisher);
    }

    /// The publisher is fixed at creation: no rotation, upgrade, delete, or transfer method.
    pub fn publisher(env: Env) -> Address {
        env.storage().instance().get(&Key::Publisher).unwrap()
    }

    /// One-time registration. The caller must be authorized as the fixed publisher.
    /// No validity of the underlying claim or final settlement is asserted.
    pub fn record(env: Env, reference: BytesN<32>, digest: BytesN<32>) -> Result<(), Error> {
        Self::publisher(env.clone()).require_auth();
        let zero = BytesN::from_array(&env, &[0; 32]);
        if reference == zero {
            return Err(Error::EmptyReference);
        }
        if digest == zero {
            return Err(Error::EmptyDigest);
        }
        let storage = env.storage().persistent();
        let key = Key::Receipt(reference);
        if storage.has(&key) {
            return Err(Error::AlreadyRecorded);
        }
        storage.set(&key, &digest);
        Ok(())
    }

    /// Public read with no auth and no write. An unavailable/archived entry is not evidence.
    pub fn lookup(env: Env, reference: BytesN<32>) -> Option<BytesN<32>> {
        env.storage().persistent().get(&Key::Receipt(reference))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use soroban_sdk::{
        testutils::{Address as _, MockAuth, MockAuthInvoke},
        IntoVal,
    };

    fn bytes(env: &Env, n: u8) -> BytesN<32> {
        BytesN::from_array(env, &[n; 32])
    }

    #[test]
    fn ledger_key_bytes_match_the_readonly_cli() {
        use soroban_sdk::xdr::ToXdr;
        let env = Env::default();
        let publisher_expected = [
            0,0,0,16, 0,0,0,1, 0,0,0,1, 0,0,0,15, 0,0,0,9,
            80,117,98,108,105,115,104,101,114,0,0,0,
        ];
        let receipt_prefix = [
            0,0,0,16, 0,0,0,1, 0,0,0,2, 0,0,0,15, 0,0,0,7,
            82,101,99,101,105,112,116,0, 0,0,0,13, 0,0,0,32,
        ];
        let p = Key::Publisher.to_xdr(&env);
        let r = Key::Receipt(bytes(&env,1)).to_xdr(&env);
        assert!(p.iter().eq(publisher_expected.into_iter()));
        assert!(r.iter().eq(receipt_prefix.into_iter().chain([1;32])));
    }

    #[test]
    fn public_reads_need_no_auth_and_missing_is_none() {
        let env = Env::default();
        let publisher = Address::generate(&env);
        let id = env.register(Registry, (&publisher,));
        let client = RegistryClient::new(&env, &id);
        assert_eq!(client.publisher(), publisher);
        assert_eq!(client.lookup(&bytes(&env, 1)), None);
        assert!(env.auths().is_empty());
    }

    #[test]
    fn absent_or_wrong_publisher_cannot_record() {
        let env = Env::default();
        let publisher = Address::generate(&env);
        let stranger = Address::generate(&env);
        let id = env.register(Registry, (&publisher,));
        let client = RegistryClient::new(&env, &id);
        let reference = bytes(&env, 1);
        let digest = bytes(&env, 2);
        assert!(client.try_record(&reference, &digest).is_err());
        assert!(client.mock_auths(&[MockAuth {
            address: &stranger,
            invoke: &MockAuthInvoke {
                contract: &id,
                fn_name: "record",
                args: (&reference, &digest).into_val(&env),
                sub_invokes: &[],
            },
        }]).try_record(&reference, &digest).is_err());
        assert_eq!(client.lookup(&reference), None);
    }

    #[test]
    fn exact_authorization_registers_once_without_overwrite() {
        let env = Env::default();
        let publisher = Address::generate(&env);
        let id = env.register(Registry, (&publisher,));
        let client = RegistryClient::new(&env, &id);
        let reference = bytes(&env, 1);
        let original = bytes(&env, 2);
        let new = bytes(&env, 3);

        client.mock_auths(&[MockAuth {
            address: &publisher,
            invoke: &MockAuthInvoke {
                contract: &id,
                fn_name: "record",
                args: (&reference, &original).into_val(&env),
                sub_invokes: &[],
            },
        }]).record(&reference, &original);
        assert_eq!(client.lookup(&reference), Some(original.clone()));
        assert_eq!(client.mock_auths(&[MockAuth {
            address: &publisher,
            invoke: &MockAuthInvoke {
                contract: &id,
                fn_name: "record",
                args: (&reference, &new).into_val(&env),
                sub_invokes: &[],
            },
        }]).try_record(&reference, &new), Err(Ok(Error::AlreadyRecorded)));
        assert_eq!(client.lookup(&reference), Some(original.clone()));
        assert_eq!(client.mock_auths(&[MockAuth {
            address: &publisher,
            invoke: &MockAuthInvoke {
                contract: &id,
                fn_name: "record",
                args: (&reference, &original).into_val(&env),
                sub_invokes: &[],
            },
        }]).try_record(&reference, &original), Err(Ok(Error::AlreadyRecorded)));
        assert_eq!(client.lookup(&reference), Some(original));
    }

    #[test]
    fn zero_reference_or_digest_rejected() {
        let env = Env::default();
        let publisher = Address::generate(&env);
        let id = env.register(Registry, (&publisher,));
        let client = RegistryClient::new(&env, &id);
        let zero = bytes(&env,0);
        let value = bytes(&env,2);
        for (reference,digest,error) in [
            (&zero,&value,Error::EmptyReference), (&value,&zero,Error::EmptyDigest)
        ] {
            assert_eq!(client.mock_auths(&[MockAuth {
                address: &publisher,
                invoke: &MockAuthInvoke {
                    contract: &id,
                    fn_name: "record",
                    args: (reference,digest).into_val(&env),
                    sub_invokes: &[],
                },
            }]).try_record(reference,digest), Err(Ok(error)));
        }
        assert_eq!(client.lookup(&value), None);
    }
}
