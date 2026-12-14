from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    Unicode,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


class User(Base):
    __tablename__ = "User"
    __table_args__ = (
        UniqueConstraint("username", name="UQ_User_Username"),
        UniqueConstraint("email", name="UQ_User_Email"),
        {"schema": "dbo"},
    )

    user_id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(100), nullable=False)
    email = Column(String(255), nullable=False)
    hashed_password = Column(String(255), nullable=False)
    is_verified = Column(Boolean, nullable=False, default=False, server_default="0")
    otp_code = Column(String(10), nullable=True)
    otp_expires_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.sysdatetime())

    documents = relationship("Document", back_populates="user")


class Document(Base):
    __tablename__ = "Document"
    __table_args__ = {"schema": "dbo"}

    document_id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("dbo.User.user_id"), nullable=True, index=True)

    document_type = Column(String(30), nullable=False)
    document_number = Column(String(50), nullable=True)
    first_name = Column(Unicode(100), nullable=True)
    last_name = Column(Unicode(100), nullable=True)
    image_path = Column(Unicode(500), nullable=True)
    dob = Column(Date, nullable=True)
    issue_date = Column(Date, nullable=True)
    exp_date = Column(Date, nullable=True)
    street_address = Column(Unicode(250), nullable=True)
    city = Column(Unicode(100), nullable=True)
    state = Column(Unicode(100), nullable=True)
    zip_code = Column(String(20), nullable=True)
    sex = Column(Unicode(20), nullable=True)
    eye_color = Column(String(30), nullable=True)
    hair_color = Column(String(30), nullable=True)
    weight = Column(Unicode(20), nullable=True)
    height = Column(Unicode(20), nullable=True)

    status = Column(String(20), nullable=False, default="Processing", server_default="Processing")
    error_code = Column(String(50), nullable=True)
    error_message = Column(Unicode(500), nullable=True)
    ai_result = Column(Text, nullable=True)
    updated_at = Column(DateTime, nullable=True, onupdate=func.sysdatetime())

    user = relationship("User", back_populates="documents")