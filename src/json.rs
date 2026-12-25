//! Minimal JSON: ordered objects, and byte strings that survive a round trip
//! even when they are not UTF-8 (stray bytes travel as `\udcXX`).

#[derive(Clone, Debug, PartialEq)]
pub enum J {
    Null,
    Bool(bool),
    Int(i64),
    F(f64),
    S(Vec<u8>),
    A(Vec<J>),
    O(Vec<(String, J)>),
}

impl From<&str> for J {
    fn from(s: &str) -> J {
        J::S(s.as_bytes().to_vec())
    }
}
impl From<String> for J {
    fn from(s: String) -> J {
        J::S(s.into_bytes())
    }
}
impl From<bool> for J {
    fn from(b: bool) -> J {
        J::Bool(b)
    }
}
impl From<i64> for J {
    fn from(b: i64) -> J {
        J::Int(b)
    }
}
impl From<usize> for J {
    fn from(b: usize) -> J {
        J::Int(b as i64)
    }
}
impl From<u64> for J {
    fn from(b: u64) -> J {
        J::Int(b as i64)
    }
}
impl From<Vec<J>> for J {
    fn from(b: Vec<J>) -> J {
        J::A(b)
    }
}

pub fn obj(kv: Vec<(&str, J)>) -> J {
    J::O(kv.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

impl J {
    pub fn push(&mut self, k: &str, v: J) {
        if let J::O(o) = self {
            o.push((k.to_string(), v));
        }
    }
    pub fn take(&mut self, k: &str) -> Option<J> {
        let J::O(o) = self else { return None };
        o.iter().position(|x| x.0 == k).map(|i| o.remove(i).1)
    }
    pub fn get(&self, k: &str) -> Option<&J> {
        match self {
            J::O(o) => o.iter().find(|(n, _)| n == k).map(|(_, v)| v),
            _ => None,
        }
    }
    pub fn bytes(&self) -> Option<&[u8]> {
        match self {
            J::S(s) => Some(s),
            _ => None,
        }
    }
    pub fn text(&self) -> String {
        let mut out = String::new();
        self.write(&mut out);
        out
    }
    fn write(&self, o: &mut String) {
        match self {
            J::Null => o.push_str("null"),
            J::Bool(b) => o.push_str(if *b { "true" } else { "false" }),
            J::Int(i) => o.push_str(&i.to_string()),
            J::F(f) => o.push_str(&if f.is_finite() { format!("{}", f) } else { "null".into() }),
            J::S(s) => write_str(s, o),
            J::A(a) => {
                o.push('[');
                for (i, x) in a.iter().enumerate() {
                    if i > 0 {
                        o.push(',');
                    }
                    x.write(o);
                }
                o.push(']');
            }
            J::O(a) => {
                o.push('{');
                for (i, (k, x)) in a.iter().enumerate() {
                    if i > 0 {
                        o.push(',');
                    }
                    write_str(k.as_bytes(), o);
                    o.push(':');
                    x.write(o);
                }
                o.push('}');
            }
        }
    }
    pub fn parse(s: &str) -> Option<J> {
        let mut p = P { s: s.as_bytes(), i: 0 };
        let v = p.val()?;
        p.ws();
        if p.i == p.s.len() {
            Some(v)
        } else {
            None
        }
    }
}

fn write_str(s: &[u8], o: &mut String) {
    o.push('"');
    let mut rest = s;
    while !rest.is_empty() {
        let (good, bad) = match std::str::from_utf8(rest) {
            Ok(g) => (g, 0),
            Err(e) => (std::str::from_utf8(&rest[..e.valid_up_to()]).unwrap(), 1),
        };
        for c in good.chars() {
            match c {
                '"' => o.push_str("\\\""),
                '\\' => o.push_str("\\\\"),
                '\n' => o.push_str("\\n"),
                '\t' => o.push_str("\\t"),
                '\r' => o.push_str("\\r"),
                c if (c as u32) < 0x20 || c as u32 == 0x7f => o.push_str(&format!("\\u{:04x}", c as u32)),
                c => o.push(c),
            }
        }
        if bad == 1 {
            o.push_str(&format!("\\udc{:02x}", rest[good.len()]));
        }
        rest = &rest[good.len() + bad..];
    }
    o.push('"');
}

struct P<'a> {
    s: &'a [u8],
    i: usize,
}

impl P<'_> {
    fn ws(&mut self) {
        while self.i < self.s.len() && self.s[self.i].is_ascii_whitespace() {
            self.i += 1;
        }
    }
    fn lit(&mut self, w: &str, v: J) -> Option<J> {
        if self.s[self.i..].starts_with(w.as_bytes()) {
            self.i += w.len();
            Some(v)
        } else {
            None
        }
    }
    fn hex4(&mut self) -> Option<u32> {
        let h = std::str::from_utf8(self.s.get(self.i..self.i + 4)?).ok()?;
        self.i += 4;
        u32::from_str_radix(h, 16).ok()
    }
    fn string(&mut self) -> Option<Vec<u8>> {
        self.i += 1;
        let mut out = vec![];
        loop {
            let c = *self.s.get(self.i)?;
            self.i += 1;
            match c {
                b'"' => return Some(out),
                b'\\' => {
                    let e = *self.s.get(self.i)?;
                    self.i += 1;
                    match e {
                        b'n' => out.push(b'\n'),
                        b't' => out.push(b'\t'),
                        b'r' => out.push(b'\r'),
                        b'b' => out.push(8),
                        b'f' => out.push(12),
                        b'u' => {
                            let mut u = self.hex4()?;
                            if (0xdc80..=0xdcff).contains(&u) {
                                out.push((u - 0xdc00) as u8);
                                continue;
                            }
                            if (0xd800..0xdc00).contains(&u) && self.s[self.i..].starts_with(b"\\u") {
                                self.i += 2;
                                let l = self.hex4()?;
                                u = 0x10000 + ((u - 0xd800) << 10) + (l.wrapping_sub(0xdc00) & 0x3ff);
                            }
                            let ch = char::from_u32(u).unwrap_or('\u{fffd}');
                            out.extend(ch.to_string().as_bytes());
                        }
                        e => out.push(e),
                    }
                }
                c => out.push(c),
            }
        }
    }
    fn val(&mut self) -> Option<J> {
        self.ws();
        match *self.s.get(self.i)? {
            b'n' => self.lit("null", J::Null),
            b't' => self.lit("true", J::Bool(true)),
            b'f' => self.lit("false", J::Bool(false)),
            b'"' => Some(J::S(self.string()?)),
            b'[' => {
                self.i += 1;
                let mut a = vec![];
                loop {
                    self.ws();
                    if *self.s.get(self.i)? == b']' {
                        self.i += 1;
                        return Some(J::A(a));
                    }
                    if !a.is_empty() {
                        if self.s[self.i] != b',' {
                            return None;
                        }
                        self.i += 1;
                    }
                    a.push(self.val()?);
                }
            }
            b'{' => {
                self.i += 1;
                let mut a = vec![];
                loop {
                    self.ws();
                    if *self.s.get(self.i)? == b'}' {
                        self.i += 1;
                        return Some(J::O(a));
                    }
                    if !a.is_empty() {
                        if self.s[self.i] != b',' {
                            return None;
                        }
                        self.i += 1;
                        self.ws();
                    }
                    if *self.s.get(self.i)? != b'"' {
                        return None;
                    }
                    let k = String::from_utf8_lossy(&self.string()?).into_owned();
                    self.ws();
                    if *self.s.get(self.i)? != b':' {
                        return None;
                    }
                    self.i += 1;
                    a.push((k, self.val()?));
                }
            }
            _ => {
                let st = self.i;
                while self.i < self.s.len() && matches!(self.s[self.i], b'0'..=b'9' | b'-' | b'+' | b'.' | b'e' | b'E') {
                    self.i += 1;
                }
                let t = std::str::from_utf8(&self.s[st..self.i]).ok()?;
                if let Ok(i) = t.parse::<i64>() {
                    Some(J::Int(i))
                } else {
                    t.parse::<f64>().ok().map(J::F)
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn bytes_round_trip() {
        let all: Vec<u8> = (0..=255).collect();
        let t = J::S(all.clone()).text();
        assert_eq!(J::parse(&t), Some(J::S(all)));
    }
    #[test]
    fn nested() {
        let t = r#"{"a":[1,-2,3.5,null,true],"b":{"c":"x\n\u00e9"}}"#;
        let j = J::parse(t).unwrap();
        assert_eq!(J::parse(&j.text()).unwrap(), j);
    }
}
