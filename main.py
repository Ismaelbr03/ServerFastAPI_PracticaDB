from typing import Annotated
from decimal import Decimal

from fastapi import Depends, FastAPI, HTTPException, Query
from sqlmodel import (SQLModel,Field,Session,create_engine,select,Relationship,Column,Numeric,ForeignKey,)
from sqlalchemy.orm import selectinload
from sqlalchemy import event

# MODELOS BASE (NO TABLAS)

class ProveedorBase(SQLModel):
    nombre: str = Field(index=True)
    contacto: str


class TiendaBase(SQLModel):
    nombre: str = Field(index=True)
    direccion: str


class ProductoBase(SQLModel):
    nombre: str = Field(index=True)
    precio: Decimal = Field(sa_column=Column(Numeric(10, 2)))


class TiendaProductoBase(SQLModel):
    stock: int

# MODELOS DE BASE DE DATOS (TABLAS)

class Proveedor(ProveedorBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

    productos: list["Producto"] = Relationship(
        back_populates="proveedor",
        sa_relationship_kwargs={
            "cascade": "all, delete-orphan",
            "passive_deletes": True,
        },
    )


class Tienda(TiendaBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

    productos: list["TiendaProducto"] = Relationship(
        back_populates="tienda",
        sa_relationship_kwargs={
            "cascade": "all, delete-orphan",
            "passive_deletes": True,
        },
    )


class Producto(ProductoBase, table=True):
    id_producto: int | None = Field(default=None, primary_key=True)

    id_proveedor: int = Field(
        sa_column=Column(
            ForeignKey("proveedor.id", ondelete="CASCADE"),
            nullable=False,
        )
    )

    proveedor: Proveedor | None = Relationship(back_populates="productos")

    tiendas: list["TiendaProducto"] = Relationship(
        back_populates="producto",
        sa_relationship_kwargs={
            "cascade": "all, delete-orphan",
            "passive_deletes": True,
        },
    )


class TiendaProducto(TiendaProductoBase, table=True):
    id_tienda: int = Field(
        sa_column=Column(
            ForeignKey("tienda.id", ondelete="CASCADE"),
            primary_key=True,
        )
    )

    id_producto: int = Field(
        sa_column=Column(
            ForeignKey("producto.id_producto", ondelete="CASCADE"),
            primary_key=True,
        )
    )

    tienda: Tienda | None = Relationship(back_populates="productos")
    producto: Producto | None = Relationship(back_populates="tiendas")

# SCHEMAS PUBLICOS (RESPONSES)

class ProveedorPublic(ProveedorBase):
    id: int


class TiendaPublic(TiendaBase):
    id: int


class ProductoPublic(ProductoBase):
    id_producto: int
    id_proveedor: int


class TiendaProductoPublic(TiendaProductoBase):
    id_tienda: int
    id_producto: int

class TiendaProductoDetalle(TiendaProductoPublic):
    nombre_producto: str
    precio: Decimal

# SCHEMAS DE CREACION

class ProductoCreate(ProductoBase):
    id_proveedor: int

# SCHEMAS DE ACTUALIZACION

class ProveedorUpdate(SQLModel):
    nombre: str | None = None
    contacto: str | None = None


class ProductoUpdate(SQLModel):
    nombre: str | None = None
    precio: Decimal | None = None


class TiendaProductoUpdate(SQLModel):
    stock: int | None = 0

class TiendaUpdate(SQLModel):
    nombre: str | None = None
    direccion: str | None = None

# CONFIGURACION BASE DE DATOS

sqlite_file_name = "database.db"
sqlite_url = f"sqlite:///{sqlite_file_name}"

engine = create_engine(sqlite_url, connect_args={"check_same_thread": False})

@event.listens_for(engine, "connect")
def enable_sqlite_foreign_keys(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()

def create_db_and_tables():
    SQLModel.metadata.create_all(engine)


def get_session():
    with Session(engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]

# APP

app = FastAPI()


@app.on_event("startup")
def on_startup():
    create_db_and_tables()

# CREATE

@app.post("/proveedores/", response_model=ProveedorPublic)
def create_proveedor(proveedor: ProveedorBase, session: SessionDep):
    db = Proveedor.model_validate(proveedor)
    session.add(db)
    session.commit()
    session.refresh(db)
    return db


@app.post("/tiendas/", response_model=TiendaPublic)
def create_tienda(tienda: TiendaBase, session: SessionDep):
    db = Tienda.model_validate(tienda)
    session.add(db)
    session.commit()
    session.refresh(db)
    return db


@app.post("/productos/", response_model=ProductoPublic)
def create_producto(producto: ProductoCreate, session: SessionDep):

    proveedor = session.get(Proveedor, producto.id_proveedor)

    if not proveedor:
        raise HTTPException(404, "Proveedor no existe")

    db_producto = Producto.model_validate(producto)
    session.add(db_producto)
    session.commit()
    session.refresh(db_producto)
    return db_producto


@app.post("/tiendas/{tienda_id}/productos/{producto_id}",response_model=TiendaProductoPublic,)
def add_producto_a_tienda(tienda_id: int,producto_id: int,data: TiendaProductoBase,session: SessionDep,):

    tienda = session.get(Tienda, tienda_id)
    if not tienda:
        raise HTTPException(404, "Tienda no existe")

    producto = session.get(Producto, producto_id)
    if not producto:
        raise HTTPException(404, "Producto no existe")

    existing = session.get(TiendaProducto, (tienda_id, producto_id))
    if existing:
        raise HTTPException(400, "El producto ya está en la tienda")

    relacion = TiendaProducto(id_tienda=tienda_id, id_producto=producto_id, stock=data.stock)
    session.add(relacion)
    session.commit()
    session.refresh(relacion)
    return relacion

# READ

@app.get("/proveedores/", response_model=list[ProveedorPublic])
def read_proveedores(
    session: SessionDep,
    offset: int = 0,
    limit: Annotated[int, Query(le=100)] = 100,
):
    return session.exec(
        select(Proveedor).offset(offset).limit(limit)
    ).all()


@app.get("/proveedores/{proveedor_id}", response_model=ProveedorPublic)
def read_proveedor_by_id(proveedor_id: int, session: SessionDep):
    proveedor = session.get(Proveedor, proveedor_id)

    if not proveedor:
        raise HTTPException(404, "Proveedor no existe")

    return proveedor


@app.get("/tiendas/", response_model=list[TiendaPublic])
def read_tiendas(
    session: SessionDep,
    offset: int = 0,
    limit: Annotated[int, Query(le=100)] = 100,
):
    return session.exec(
        select(Tienda).offset(offset).limit(limit)
    ).all()


@app.get("/tiendas/{tienda_id}", response_model=TiendaPublic)
def read_tienda_by_id(tienda_id: int, session: SessionDep):
    tienda = session.get(Tienda, tienda_id)

    if not tienda:
        raise HTTPException(404, "Tienda no existe")

    return tienda

@app.get("/tiendas/{tienda_id}/productos/", response_model=list[TiendaProductoDetalle])
def get_productos_de_tienda(tienda_id: int, session: SessionDep):

    tienda = session.get(Tienda, tienda_id)
    if not tienda:
        raise HTTPException(404, "Tienda no existe")

    productos_tienda = session.exec(
        select(TiendaProducto).where(TiendaProducto.id_tienda == tienda_id)
    ).all()

    result = []
    for tp in productos_tienda:
        result.append(TiendaProductoDetalle(
            id_tienda=tp.id_tienda,
            id_producto=tp.id_producto,
            stock=tp.stock,
            nombre_producto=tp.producto.nombre,
            precio=tp.producto.precio
        ))

    return result


@app.get("/productos/", response_model=list[ProductoPublic])
def read_productos(
    session: SessionDep,
    offset: int = 0,
    limit: Annotated[int, Query(le=100)] = 100,
):
    return session.exec(
        select(Producto).offset(offset).limit(limit)
    ).all()


@app.get("/productos/{producto_id}", response_model=ProductoPublic)
def read_producto_by_id(producto_id: int, session: SessionDep):
    producto = session.get(Producto, producto_id)

    if not producto:
        raise HTTPException(404, "Producto no existe")

    return producto

# UPDATE

@app.patch("/proveedores/{proveedor_id}", response_model=ProveedorPublic)
def update_proveedor(proveedor_id: int,proveedor_update: ProveedorUpdate,session: SessionDep,):
    proveedor = session.get(Proveedor, proveedor_id)

    if not proveedor:
        raise HTTPException(404, "Proveedor no existe")

    data = proveedor_update.model_dump(exclude_unset=True)

    proveedor.sqlmodel_update(data)

    session.add(proveedor)
    session.commit()
    session.refresh(proveedor)
    return proveedor

@app.patch("/tiendas/{tienda_id}", response_model=TiendaPublic)
def update_tienda(tienda_id: int,tienda_update: TiendaUpdate,session: SessionDep,):
    tienda = session.get(Tienda, tienda_id)

    if not tienda:
        raise HTTPException(404, "Tienda no existe")

    data = tienda_update.model_dump(exclude_unset=True)

    tienda.sqlmodel_update(data)

    session.add(tienda)
    session.commit()
    session.refresh(tienda)
    return tienda

@app.patch("/productos/{producto_id}", response_model=ProductoPublic)
def update_producto(producto_id: int,producto_update: ProductoUpdate,session: SessionDep,):
    producto = session.get(Producto, producto_id)

    if not producto:
        raise HTTPException(404, "Producto no existe")

    data = producto_update.model_dump(exclude_unset=True)

    producto.sqlmodel_update(data)

    session.add(producto)
    session.commit()
    session.refresh(producto)
    return producto

@app.patch("/tiendas/{tienda_id}/productos/{producto_id}",response_model=TiendaProductoPublic,)
def update_stock(tienda_id: int,producto_id: int,stock_update: TiendaProductoUpdate,session: SessionDep,):
    relacion = session.get(TiendaProducto, (tienda_id, producto_id))

    if not relacion:
        raise HTTPException(404, "Relación tienda-producto no existe")

    data = stock_update.model_dump(exclude_unset=True)

    relacion.sqlmodel_update(data)

    session.add(relacion)
    session.commit()
    return relacion

# DELETE

@app.delete("/proveedores/{proveedor_id}",)
def delete_proveedor(proveedor_id: int,session: SessionDep,):
    proveedor = session.get(Proveedor, proveedor_id)

    if not proveedor:
        raise HTTPException(404, "Proveedor no existe")

    session.delete(proveedor)
    session.commit()

@app.delete("/tiendas/{tienda_id}",)
def delete_tienda(tienda_id: int,session: SessionDep,):
    tienda = session.get(Tienda, tienda_id)

    if not tienda:
        raise HTTPException(404, "Tienda no existe")

    session.delete(tienda)
    session.commit()

@app.delete("/productos/{producto_id}",)
def delete_producto(producto_id: int,session: SessionDep,):
    producto = session.get(Producto, producto_id)

    if not producto:
        raise HTTPException(404, "Producto no existe")

    session.delete(producto)
    session.commit()

@app.delete("/tiendas/{tienda_id}/productos/{producto_id}",)
def delete_producto_de_tienda(
    tienda_id: int,
    producto_id: int,
    session: SessionDep,
):
    relacion = session.get(TiendaProducto, (tienda_id, producto_id))

    if not relacion:
        raise HTTPException(404, "Relación tienda-producto no existe")

    session.delete(relacion)
    session.commit()


