"""Shared operator password for a small hosted demonstration, before data access."""
import hashlib
import hmac


def password_matches(expected, supplied):
    return hmac.compare_digest(expected.encode("utf-8"), supplied.encode("utf-8"))


def require_access(st, cloud, password):
    if cloud and len(password) < 12:
        st.error("Cloud setup incomplete: set APP_PASSWORD to a private password of at least 12 characters in app secrets.")
        st.stop()
    if not password:
        return
    fingerprint = hashlib.sha256(password.encode("utf-8")).hexdigest()
    if st.session_state.get("_operator_access") == fingerprint:
        return
    st.title("VibeLens operator sign-in")
    st.caption("This demonstration shares one monitoring session and its saved data among authorized operators.")
    with st.form("operator-sign-in"):
        st.text_input("Operator password", type="password", key="_operator_password")
        submitted = st.form_submit_button("Sign in")
    if submitted:
        supplied = st.session_state.pop("_operator_password", "")
        if password_matches(password, supplied):
            st.session_state._operator_access = fingerprint
            st.rerun()
        else:
            st.error("Incorrect operator password.")
    st.stop()
