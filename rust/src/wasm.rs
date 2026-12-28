//! A single worker owns one engine. The host provides bounded UTF-8 strings and optional CJK data,
//! and borrows the returned bytes until the next exported call.
use crate::{layers, mov::Movie, Engine, Layer, Options, END, START};
use std::cell::RefCell;

#[derive(Default)]
struct State {
    input: Vec<u8>,
    engine: Option<Engine>,
    movie: Option<Movie>,
    output: Vec<u8>,
}
thread_local! { static STATE: RefCell<State> = RefCell::new(State::default()); }

#[no_mangle]
pub extern "C" fn input() -> *mut u8 {
    STATE.with_borrow_mut(|state| {
        state.input.resize(512, 0);
        state.input.as_mut_ptr()
    })
}

fn init(
    state: &mut State,
    a: usize,
    b: usize,
    width: usize,
    sharpness: f32,
    flags: u32,
    layer: usize,
) -> Result<(), String> {
    if a > 256 || b > 256 || state.input.len() < a + b {
        return Err("标题过长".into());
    }
    let title = std::str::from_utf8(&state.input[..a]).map_err(|_| "主标题编码错误")?;
    let sub = std::str::from_utf8(&state.input[a..a + b]).map_err(|_| "副标题编码错误")?;
    let options = Options {
        width,
        sharpness,
        lights: flags & 1 != 0,
        line: flags & 2 != 0,
        burst: flags & 4 != 0,
        reference: false,
    };
    let selected = [
        Layer::Title,
        Layer::Caption,
        Layer::Shade,
        Layer::Both,
        Layer::All,
    ];
    let layer = *selected.get(layer).ok_or("请选择有效图层")?;
    state.engine = Some(Engine::new(title, sub, options, layer)?);
    state.movie = None;
    Ok(())
}

#[no_mangle]
pub extern "C" fn initialize(
    a: usize,
    b: usize,
    width: usize,
    sharpness: f32,
    flags: u32,
    layer: usize,
) -> usize {
    STATE.with_borrow_mut(
        |state| match init(state, a, b, width, sharpness, flags, layer) {
            Ok(()) => 0,
            Err(e) => {
                state.output = e.into_bytes();
                state.output.len()
            }
        },
    )
}

#[no_mangle]
pub extern "C" fn output() -> *const u8 {
    STATE.with_borrow(|s| s.output.as_ptr())
}

#[no_mangle]
pub extern "C" fn frame(n: i32, opaque: bool) -> *const u8 {
    assert!((START..END).contains(&n));
    STATE.with_borrow_mut(|s| s.engine.as_mut().unwrap().render(n, opaque).as_ptr())
}

#[no_mangle]
pub extern "C" fn foreground(n: i32) -> *const u8 {
    assert!((START..END).contains(&n));
    STATE.with_borrow_mut(|s| {
        let engine = s.engine.as_mut().unwrap();
        engine.foreground(&crate::sample(n));
        engine.rgba.as_ptr()
    })
}

#[no_mangle]
pub extern "C" fn veil_strength(n: i32) -> f32 {
    assert!((START..END).contains(&n));
    crate::sample(n).shade
}

#[no_mangle]
pub extern "C" fn veil(k: f32) -> usize {
    STATE.with_borrow_mut(|s| {
        let veil = s.engine.as_ref().unwrap().shade.as_ref().unwrap();
        veil.pack(&mut s.output, k);
        s.output.len()
    })
}

#[no_mangle]
pub extern "C" fn background() -> usize {
    STATE.with_borrow_mut(|s| {
        let scale = s.engine.as_ref().unwrap().width / 1920;
        let bg = layers::neutral(scale);
        s.output.clear();
        s.output.reserve(bg.len() / 3 * 4);
        for p in bg.as_chunks::<3>().0 {
            s.output.extend_from_slice(&[p[0], p[1], p[2], 255]);
        }
        s.output.len()
    })
}

#[no_mangle]
pub extern "C" fn qtrle(n: i32) -> usize {
    STATE.with_borrow_mut(|s| {
        let engine = s.engine.as_mut().unwrap();
        let w = engine.width;
        let mov = s.movie.get_or_insert_with(|| Movie::new(w, w * 9 / 16));
        s.output = mov.frame(engine.render(n, false));
        s.output.len()
    })
}

#[no_mangle]
pub extern "C" fn movie_part(header: bool) -> usize {
    STATE.with_borrow_mut(|s| {
        let mov = s.movie.as_ref().unwrap();
        s.output = if header { mov.header() } else { mov.finish() };
        s.output.len()
    })
}

// The reference engine and the Release decoder provide straight RGBA8.
// Keep this path separate: encoding must never redraw the frame.
#[no_mangle]
pub extern "C" fn start_movie(width: usize) -> *mut u8 {
    assert!(matches!(width, 1920 | 3840));
    let height = width * 9 / 16;
    STATE.with_borrow_mut(|state| {
        state.movie = Some(Movie::new(width, height));
        state.input.resize(width * height * 4, 0);
        state.input.as_mut_ptr()
    })
}

#[no_mangle]
pub extern "C" fn encode_rgba() -> usize {
    STATE.with_borrow_mut(|state| {
        state.output = state.movie.as_mut().unwrap().frame(&state.input);
        state.output.len()
    })
}
