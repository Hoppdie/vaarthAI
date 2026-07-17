use enigo::{Enigo, Keyboard, Settings as EnigoSettings};

/// Type text into whatever window currently has focus.
pub fn type_text(text: &str) -> Result<(), String> {
    let mut enigo = Enigo::new(&EnigoSettings::default()).map_err(|e| e.to_string())?;
    enigo.text(text).map_err(|e| e.to_string())
}
