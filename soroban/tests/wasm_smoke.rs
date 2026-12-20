use caillou_receipt_registry::RegistryClient;
use soroban_sdk::{testutils::Address as _, Address, BytesN, Env};

/// Run explicitly against the compiled release build, no network/credentials.
#[test]
#[ignore = "set CAILLOU_REGISTRY_WASM to a compiled release Wasm"]
fn release_wasm_executes_on_local_soroban_host() {
    let path = std::env::var("CAILLOU_REGISTRY_WASM").expect("CAILLOU_REGISTRY_WASM");
    let wasm = std::fs::read(path).expect("read release Wasm");
    let env = Env::default();
    let publisher = Address::generate(&env);
    let id = env.register(wasm.as_slice(), (&publisher,));
    let client = RegistryClient::new(&env, &id);
    let reference = BytesN::from_array(&env, &[1; 32]);
    let digest = BytesN::from_array(&env, &[2; 32]);
    let overwrite = BytesN::from_array(&env, &[3; 32]);

    assert_eq!(client.publisher(), publisher);
    assert_eq!(client.lookup(&reference), None);
    assert!(client.try_record(&reference, &digest).is_err());
    client.mock_all_auths().record(&reference, &digest);
    assert_eq!(client.lookup(&reference), Some(digest.clone()));
    assert!(client.mock_all_auths().try_record(&reference, &overwrite).is_err());
    assert_eq!(client.lookup(&reference), Some(digest));
}
